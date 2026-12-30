variable "region" {
  type    = string
  default = "us-east-1"
}
variable "ambiente" {
  type        = string
  description = "dev, hml ou prd"
}
variable "modelos_bedrock_arns" {
  type        = list(string)
  description = "ARNs dos modelos que o pipeline pode chamar"
}
variable "leitores_gold_arns" {
  type        = list(string)
  description = "Papéis com leitura na gold (analistas, assistente de IA)"
  default     = []
}
variable "orcamento_mensal_usd" {
  type    = string
  default = "500"
}
variable "emails_alerta" {
  type    = list(string)
  default = []
}
