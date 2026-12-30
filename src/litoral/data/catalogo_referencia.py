"""Catálogo de referência do caso fictício (marcas e produtos inventados).

Serve de dado mestre: o gerador de dados usa para criar as descrições "sujas" que chegam dos
fornecedores, e o dicionário de marcas alimenta a linha de base por regras do enriquecimento.
"""
from __future__ import annotations

# produto, marca, concentração, forma, quantidade, unidade, categoria
PRODUTOS: list[tuple[str, str, str | None, str, int, str, str]] = [
    ("Dipirona Sódica", "Medfarma", "500mg", "comprimido", 10, "un", "MEDICAMENTO"),
    ("Paracetamol", "Genérico Litoral", "750mg", "comprimido", 20, "un", "MEDICAMENTO"),
    ("Ibuprofeno", "Analgex", "400mg", "cápsula", 8, "un", "MEDICAMENTO"),
    ("Loratadina", "Medfarma", "10mg", "comprimido", 12, "un", "MEDICAMENTO"),
    ("Omeprazol", "Gastrobem", "20mg", "cápsula", 28, "un", "MEDICAMENTO"),
    ("Amoxicilina", "Medfarma", "500mg", "cápsula", 21, "un", "MEDICAMENTO"),
    ("Losartana Potássica", "Genérico Litoral", "50mg", "comprimido", 30, "un", "MEDICAMENTO"),
    ("Cetirizina", "Alergix", "10mg", "comprimido", 12, "un", "MEDICAMENTO"),
    ("Simeticona", "Gastrobem", "75mg/ml", "gotas", 15, "ml", "MEDICAMENTO"),
    ("Vitamina C", "VitaLab", "1g", "comprimido efervescente", 10, "un", "SUPLEMENTO"),
    ("Vitamina D3", "VitaLab", "2000UI", "cápsula", 30, "un", "SUPLEMENTO"),
    ("Ômega 3", "NutriMar", "1000mg", "cápsula", 60, "un", "SUPLEMENTO"),
    ("Whey Protein", "NutriMar", None, "pó", 900, "g", "SUPLEMENTO"),
    ("Protetor Solar FPS 50", "DermaSol", None, "loção", 200, "ml", "DERMOCOSMETICO"),
    ("Água Micelar", "DermaSol", None, "líquido", 250, "ml", "DERMOCOSMETICO"),
    ("Sérum Vitamina C", "Pureza", None, "sérum", 30, "ml", "DERMOCOSMETICO"),
    ("Hidratante Facial", "Pureza", None, "creme", 50, "g", "DERMOCOSMETICO"),
    ("Shampoo Anticaspa", "Capilar+", None, "líquido", 200, "ml", "HIGIENE"),
    ("Creme Dental", "Sorriso", None, "pasta", 90, "g", "HIGIENE"),
    ("Escova Dental Macia", "Sorriso", None, "unidade", 1, "un", "HIGIENE"),
    ("Sabonete Líquido", "Pureza", None, "líquido", 250, "ml", "HIGIENE"),
    ("Fralda Infantil G", "BebêBem", None, "unidade", 36, "un", "INFANTIL"),
    ("Lenço Umedecido", "BebêBem", None, "unidade", 48, "un", "INFANTIL"),
    ("Pomada para Assaduras", "BebêBem", None, "pomada", 30, "g", "INFANTIL"),
]

MARCAS: list[str] = sorted({p[1] for p in PRODUTOS})

CATEGORIAS = ["MEDICAMENTO", "SUPLEMENTO", "DERMOCOSMETICO", "HIGIENE", "INFANTIL"]
