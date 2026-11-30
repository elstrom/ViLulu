"""Pydantic schemas for product catalog, FAQ cache, and retrieval results."""

from __future__ import annotations

from typing import Any
from pydantic import BaseModel, Field


class ProductSchema(BaseModel):
    """Structured e-commerce catalog product record."""

    id: str
    sku: str
    etalase_no: int
    name: str
    brand: str
    category: str
    variants: list[str] = Field(default_factory=list)
    normal_price: int
    promo_price: int
    discount_percent: int
    stock: int
    promo_tag: str
    pitch_highlight: str
    specs: dict[str, Any] = Field(default_factory=dict)
    image_url: str

    def to_searchable_text(self) -> str:
        """Build normalized text representation for hybrid indexing."""
        specs_text = " ".join(f"{k} {v}" for k, v in self.specs.items())
        variants_text = " ".join(self.variants)
        return (
            f"{self.id} {self.sku} etalase {self.etalase_no} {self.name} "
            f"{self.brand} {self.category} {variants_text} {self.promo_tag} "
            f"{self.pitch_highlight} {specs_text}"
        ).lower()

    def to_prompt_summary(self) -> str:
        """Compact factual representation injected into LLM prompt."""
        promo_fmt = f"Rp{self.promo_price:,}".replace(",", ".")
        normal_fmt = f"Rp{self.normal_price:,}".replace(",", ".")
        variants = ", ".join(self.variants)
        return (
            f"[{self.id} | Etalase {self.etalase_no} | SKU {self.sku}] "
            f"{self.name} ({self.brand}) | Harga Normal: {normal_fmt} | "
            f"Harga Promo: {promo_fmt} (Diskon {self.discount_percent}%) | "
            f"Stok: {self.stock} | Varian: {variants} | Keunggulan: {self.pitch_highlight}"
        )


class FAQItemSchema(BaseModel):
    """Structured operational FAQ entry for Layer 3 semantic cache."""

    id: str
    question: str
    keywords: list[str]
    answer: str

    def to_searchable_text(self) -> str:
        return f"{self.question} {' '.join(self.keywords)}".lower()


class SearchHit(BaseModel):
    """Hybrid RAG retrieval hit with score and source product dict."""

    product: dict[str, Any]
    score: float
    match_reason: str


class FAQHit(BaseModel):
    """Semantic FAQ cache match result."""

    faq: dict[str, Any]
    score: float
    is_direct_answer: bool
