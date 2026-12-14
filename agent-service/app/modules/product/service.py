from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.product.models import Product
from app.modules.product.repository import ProductRepository


class ProductService:
    def __init__(self, session: AsyncSession):
        """使用当前请求的数据库会话初始化产品仓储。"""
        self.session = session
        self.repository = ProductRepository(self.session)

    async def list_products(self, category: str | None = None) -> list[Product]:
        """查询商城展示的在售保险产品。

        :param category: 可选的险种编码，为空时查询所有险种。
        :return: 按产品 ID 升序排列的产品列表。
        """
        return await self.repository.find_by_category(category)

    async def list_candidates(
        self,
        categories: list[str],
        premium_min: Decimal | None,
        limit_per_category: int,
    ) -> list[Product]:
        """按险种首次出现的顺序去重，分别查询后合并候选产品。

        :param categories: 参与推荐的险种编码列表。
        :param premium_min: 非零时仅保留最低保费严格小于该值的产品。
        :param limit_per_category: 每个险种最多返回的产品数。
        :return: 按险种顺序合并的列表，同一险种内按最低保费升序排列。
        """
        candidate_products: list[Product] = []

        for category in dict.fromkeys(categories):
            products = await self.repository.find_limited_by_category(
                category=category,
                premium_min=premium_min,
                limit=limit_per_category,
            )
            candidate_products.extend(products)
        return candidate_products
