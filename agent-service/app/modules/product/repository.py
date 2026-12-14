from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.product.models import Product


class ProductRepository:
    def __init__(self, session: AsyncSession):
        """使用当前请求的异步数据库会话查询保险产品。"""
        self.session = session

    async def find_by_category(self, category: str | None = None) -> list[Product]:
        """按险种查询在售产品。

        :param category: 险种编码，为空时查询所有险种。
        :return: 按产品 ID 升序排列的在售产品列表。
        """
        # 1.组装查询条件
        conditions = [Product.status == "active"]
        if category:
            conditions.append(Product.category == category)
        # 2.查询产品列表
        products = await self.session.scalars(
            select(Product).where(*conditions).order_by(Product.id.asc())
        )
        return products.all()

    async def find_limited_by_category(
        self,
        category: str,
        premium_min: Decimal | None,
        limit: int,
    ) -> list[Product]:
        """按最低保费从低到高选取指定险种的在售产品。

        :param category: 要查询的险种编码。
        :param premium_min: 非零时仅保留最低保费严格小于该值的产品。
        :param limit: 最多返回的产品数。
        :return: 候选产品列表。保费相同时按产品 ID 升序排列，缺少保费的排在最后。
        """
        conditions = [Product.status == "active", Product.category == category]
        if premium_min:
            conditions.append(Product.min_premium < premium_min)

        products = await self.session.scalars(
            select(Product)
            .where(*conditions)
            .order_by(
                Product.min_premium.asc().nullslast(),
                Product.id.asc(),
            )
            .limit(limit)
        )
        return products.all()
