from decimal import Decimal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.infra.database import get_session
from app.modules.product.schemas import ProductResponse
from app.modules.product.service import ProductService

router = APIRouter(prefix="/api/v1/products", tags=["products"])


def get_product_service(session: AsyncSession = Depends(get_session)) -> ProductService:
    """使用当前请求的数据库会话创建产品服务，供路由依赖注入。"""
    return ProductService(session=session)


@router.get("", response_model=list[ProductResponse], summary="查询保险产品列表")
async def list_products(
    category: str | None = None,
    service: ProductService = Depends(get_product_service),
) -> list[ProductResponse]:
    """按险种筛选在售产品，未指定险种时返回所有在售产品。"""
    return await service.list_products(category=category)


@router.get("/candidates", response_model=list[ProductResponse], summary="查询推荐候选产品")
async def list_candidates(
    categories: list[str] = Query(min_length=1),
    premium_min: Decimal | None = None,
    limit_per_category: int = 5,
    service: ProductService = Depends(get_product_service),
) -> list[ProductResponse]:
    """按险种分别筛选候选产品，每个险种默认最多返回 5 款。"""
    return await service.list_candidates(
        categories=categories,
        premium_min=premium_min,
        limit_per_category=limit_per_category,
    )
