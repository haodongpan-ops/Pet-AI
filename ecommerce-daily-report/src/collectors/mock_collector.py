"""
Mock collector that generates deterministic, realistic fake data.

The seed is derived from the platform name and the report date so the same
call always returns the same numbers — useful for testing and CI.
"""
import random
from datetime import date, datetime
from typing import Dict, List

from src.models import CollectorConfig, PlatformDailyData, ProductSales
from .base_collector import BaseCollector


# ---------------------------------------------------------------------------
# Realistic pet-product catalogue used for mock data generation.
# ---------------------------------------------------------------------------

_PET_PRODUCTS: List[Dict] = [
    {"id": "PP-001", "name": "Royal Canin Adult Dog Food 15kg"},
    {"id": "PP-002", "name": "Hill's Science Diet Cat Food 7kg"},
    {"id": "PP-003", "name": "Purina Pro Plan Puppy Chicken 12kg"},
    {"id": "PP-004", "name": "Whiskas Tuna Wet Food 24-Pack"},
    {"id": "PP-005", "name": "Pet Dent Enzymatic Toothpaste Kit"},
    {"id": "PP-006", "name": "Adaptil Calm Collar for Dogs"},
    {"id": "PP-007", "name": "Feliway Classic Plug-in Diffuser"},
    {"id": "PP-008", "name": "Kong Classic Rubber Chew Toy L"},
    {"id": "PP-009", "name": "FURminator deShedding Tool for Cats"},
    {"id": "PP-010", "name": "Advantage II Flea Treatment 6-Pack"},
    {"id": "PP-011", "name": "Nexgard Spectra Tick & Flea Chews 6-Pack"},
    {"id": "PP-012", "name": "Milbemax All-Wormer Tablets 2-Pack"},
    {"id": "PP-013", "name": "Aqueon LED Aquarium Kit 20 Gallon"},
    {"id": "PP-014", "name": "Kaytee Fiesta Hamster & Gerbil Food 2.5lb"},
    {"id": "PP-015", "name": "PetSafe Easy Walk No-Pull Harness M"},
]

# Currency per platform (default USD for unknown platforms).
_PLATFORM_CURRENCY: Dict[str, str] = {
    "takealot": "ZAR",
    "makro": "ZAR",
    "amazon": "USD",
    "shopify": "GBP",
}


class MockCollector(BaseCollector):
    """
    Returns deterministic mock :class:`~src.models.PlatformDailyData`.

    The pseudo-random seed is ``hash(f"{platform}_{report_date.isoformat()}")
    % (2**32)``, guaranteeing reproducible output for the same platform/date
    combination across processes.
    """

    def collect(self, report_date: date) -> PlatformDailyData:
        """Generate and return mock sales data for *report_date*."""
        platform = self.config.platform
        seed = hash(f"{platform}_{report_date.isoformat()}") % (2 ** 32)
        rng = random.Random(seed)

        currency = _PLATFORM_CURRENCY.get(platform, "USD")

        # --- Headline metrics ------------------------------------------------
        total_sales = round(rng.uniform(5_000, 50_000), 2)
        order_count = rng.randint(50, 500)
        average_order_value = round(total_sales / order_count, 2)

        # --- Top products (pick 5 from catalogue) ----------------------------
        chosen = rng.sample(_PET_PRODUCTS, k=5)
        top_products: List[ProductSales] = []
        remaining = total_sales
        for i, product in enumerate(chosen):
            # Last product gets whatever revenue is left so totals are coherent.
            if i == len(chosen) - 1:
                revenue = round(remaining, 2)
            else:
                revenue = round(rng.uniform(remaining * 0.05, remaining * 0.45), 2)
                remaining -= revenue

            qty = rng.randint(1, max(1, int(revenue / 50)))
            top_products.append(
                ProductSales(
                    product_id=product["id"],
                    product_name=product["name"],
                    quantity_sold=qty,
                    revenue=revenue,
                    currency=currency,
                )
            )

        # Sort descending by revenue (matches what real collectors would do).
        top_products.sort(key=lambda p: p.revenue, reverse=True)

        # --- Synthetic raw orders --------------------------------------------
        raw_orders = self._generate_raw_orders(rng, order_count, currency, top_products)

        self.logger.info(
            "MockCollector generated data for platform=%s date=%s "
            "(seed=%d, orders=%d, total_sales=%.2f %s).",
            platform,
            report_date.isoformat(),
            seed,
            order_count,
            total_sales,
            currency,
        )

        return PlatformDailyData(
            platform=platform,
            report_date=report_date,
            total_sales=total_sales,
            currency=currency,
            order_count=order_count,
            average_order_value=average_order_value,
            top_products=top_products,
            raw_orders=raw_orders,
            collected_at=datetime.utcnow(),
            is_mock=True,
        )

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _generate_raw_orders(
        self,
        rng: random.Random,
        order_count: int,
        currency: str,
        top_products: List[ProductSales],
    ) -> List[Dict]:
        """Return a list of lightweight synthetic order dicts."""
        orders = []
        # Synthesise up to min(order_count, 50) raw orders to avoid bloat.
        sample_size = min(order_count, 50)

        for i in range(sample_size):
            order_value = round(rng.uniform(20, 500), 2)
            product = rng.choice(top_products)
            orders.append(
                {
                    "order_id": f"MOCK-{self.config.platform.upper()}-{i + 1:05d}",
                    "order_value": order_value,
                    "currency": currency,
                    "line_items": [
                        {
                            "product_id": product.product_id,
                            "product_name": product.product_name,
                            "quantity": rng.randint(1, 3),
                            "price": round(order_value / rng.randint(1, 3), 2),
                            "currency": currency,
                        }
                    ],
                }
            )
        return orders
