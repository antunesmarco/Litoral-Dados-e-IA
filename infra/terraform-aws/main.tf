# Infraestrutura do lakehouse na AWS (preferência da vaga). Não aplicado nesta demonstração:
# serve para mostrar como as camadas, o catálogo, o controle de acesso e o custo viram código.
terraform {
  required_version = ">= 1.6"
  required_providers {
    aws = { source = "hashicorp/aws", version = "~> 5.0" }
  }
  backend "s3" {} # bucket e chave do estado vêm do pipeline (-backend-config)
}

provider "aws" {
  region = var.region
  default_tags { tags = { projeto = "litoral-dados-ia", ambiente = var.ambiente, dono = "time-dados" } }
}

locals {
  camadas = ["bronze", "silver", "gold"]
}

# Um bucket por camada, criptografado, versionado e sem acesso público
resource "aws_s3_bucket" "camada" {
  for_each = toset(local.camadas)
  bucket   = "litoral-${var.ambiente}-${each.key}"
}

resource "aws_s3_bucket_versioning" "camada" {
  for_each = aws_s3_bucket.camada
  bucket   = each.value.id
  versioning_configuration { status = "Enabled" }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "camada" {
  for_each = aws_s3_bucket.camada
  bucket   = each.value.id
  rule {
    apply_server_side_encryption_by_default { sse_algorithm = "aws:kms" }
  }
}

resource "aws_s3_bucket_public_access_block" "camada" {
  for_each                = aws_s3_bucket.camada
  bucket                  = each.value.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# Catálogo: um database do Glue por camada
resource "aws_glue_catalog_database" "camada" {
  for_each = toset(local.camadas)
  name     = "litoral_${var.ambiente}_${each.key}"
}

# Papel do pipeline: lê bronze, escreve silver e gold
resource "aws_iam_role" "pipeline" {
  name               = "litoral-${var.ambiente}-pipeline"
  assume_role_policy = data.aws_iam_policy_document.assume_glue.json
}

data "aws_iam_policy_document" "assume_glue" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["glue.amazonaws.com"]
    }
  }
}

data "aws_iam_policy_document" "pipeline" {
  statement {
    sid       = "LerBronze"
    actions   = ["s3:GetObject", "s3:ListBucket"]
    resources = [aws_s3_bucket.camada["bronze"].arn, "${aws_s3_bucket.camada["bronze"].arn}/*"]
  }
  statement {
    sid     = "EscreverSilverGold"
    actions = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject", "s3:ListBucket"]
    resources = flatten([for c in ["silver", "gold"] : [aws_s3_bucket.camada[c].arn, "${aws_s3_bucket.camada[c].arn}/*"]])
  }
  statement {
    sid       = "ChamarLLM"
    actions   = ["bedrock:InvokeModel", "bedrock:Converse"]
    resources = var.modelos_bedrock_arns
  }
}

resource "aws_iam_role_policy" "pipeline" {
  role   = aws_iam_role.pipeline.id
  policy = data.aws_iam_policy_document.pipeline.json
}

# Controle de acesso: analistas e o assistente de IA só leem a gold (equivale ao config/access.yaml)
resource "aws_lakeformation_permissions" "gold_leitura" {
  for_each    = toset(var.leitores_gold_arns)
  principal   = each.value
  permissions = ["SELECT", "DESCRIBE"]
  table {
    database_name = aws_glue_catalog_database.camada["gold"].name
    wildcard      = true
  }
}

# Custo sob controle: alerta de orçamento mensal (inclui o gasto com Bedrock)
resource "aws_budgets_budget" "mensal" {
  name         = "litoral-${var.ambiente}-mensal"
  budget_type  = "COST"
  limit_amount = var.orcamento_mensal_usd
  limit_unit   = "USD"
  time_unit    = "MONTHLY"
  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 80
    threshold_type             = "PERCENTAGE"
    notification_type          = "FORECASTED"
    subscriber_email_addresses = var.emails_alerta
  }
}
