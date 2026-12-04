from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from models import Ingredient, Recipe


async def create_recipe(
    session: AsyncSession,
    name: str,
    cook_time_minutes: int,
    description: str,
    ingredients: list[str],
) -> Recipe:
    recipe = Recipe(
        name=name,
        cook_time_minutes=cook_time_minutes,
        description=description,
        views=0,
    )
    for ing in ingredients:
        recipe.ingredients.append(Ingredient(name=ing))
    session.add(recipe)
    await session.commit()
    await session.refresh(recipe)
    return recipe


async def list_recipes_sorted(
    session: AsyncSession, offset: int = 0, limit: int = 100
) -> list[Recipe]:
    stmt = select(Recipe).order_by(
        Recipe.views.desc(),
        Recipe.cook_time_minutes.asc(),
        Recipe.id.asc(),
    )
    res = await session.execute(stmt.offset(offset).limit(limit))
    return list(res.scalars().all())


async def get_recipe_by_id(session: AsyncSession, recipe_id: int) -> Recipe | None:
    stmt = select(Recipe).where(Recipe.id == recipe_id)
    res = await session.execute(stmt)
    return res.scalar_one_or_none()


async def increment_views_and_get(session: AsyncSession, recipe_id: int) -> Recipe | None:
    stmt = (
        update(Recipe)
        .where(Recipe.id == recipe_id)
        .values(views=Recipe.views + 1)
        .returning(Recipe.id)
    )
    updated_id = (await session.execute(stmt)).scalar_one_or_none()
    if updated_id is None:
        await session.rollback()
        return None
    recipe = await get_recipe_by_id(session, updated_id)
    await session.commit()
    return recipe
