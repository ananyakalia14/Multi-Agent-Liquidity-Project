from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    ApprovalRequest,
    BankAccount,
    CollateralRecord,
    Entity,
    FinancialTransaction,
    ForecastResult,
    FundingSource,
    FundingStrategy,
    LiquidityPosition,
    StressAssessment,
    TreasuryAction,
)
from app.db.session import get_db
from app.schemas.financial import (
    ApprovalRequestResponse,
    BankAccountResponse,
    CollateralRecordResponse,
    EntityCreateRequest,
    EntityResponse,
    FinancialTransactionResponse,
    ForecastResultResponse,
    FundingSourceResponse,
    FundingStrategyResponse,
    LiquidityPositionResponse,
    StressAssessmentResponse,
    TreasuryActionResponse,
)

router = APIRouter(tags=["Financial Data"])


@router.get("/entities", response_model=list[EntityResponse])
def list_entities(db: Annotated[Session, Depends(get_db)]) -> list[Entity]:
    return db.execute(select(Entity).order_by(Entity.entity_id.asc())).scalars().all()


@router.post("/entities", response_model=EntityResponse, status_code=status.HTTP_201_CREATED)
def create_entity(
    body: EntityCreateRequest,
    db: Annotated[Session, Depends(get_db)],
) -> Entity:
    if db.get(Entity, body.entity_id) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Entity '{body.entity_id}' already exists.",
        )
    entity = Entity(
        entity_id=body.entity_id,
        name=body.name,
        base_currency=body.base_currency.upper(),
        entity_type=body.entity_type,
        country_code=body.country_code.upper(),
        is_synthetic=body.is_synthetic,
    )
    db.add(entity)
    db.commit()
    db.refresh(entity)
    return entity


@router.get("/entities/{entity_id}/accounts", response_model=list[BankAccountResponse])
def list_entity_accounts(
    entity_id: str,
    db: Annotated[Session, Depends(get_db)],
) -> list[BankAccount]:
    return (
        db.execute(
            select(BankAccount)
            .where(BankAccount.entity_id == entity_id)
            .order_by(BankAccount.account_id.asc())
        )
        .scalars()
        .all()
    )


@router.get("/entities/{entity_id}/transactions", response_model=list[FinancialTransactionResponse])
def list_entity_transactions(
    entity_id: str,
    db: Annotated[Session, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=1000)] = 200,
    scenario_tag: str | None = None,
) -> list[FinancialTransaction]:
    stmt = select(FinancialTransaction).where(FinancialTransaction.entity_id == entity_id)
    if scenario_tag:
        stmt = stmt.where(FinancialTransaction.scenario_tag == scenario_tag)
    stmt = stmt.order_by(FinancialTransaction.value_date.desc(), FinancialTransaction.transaction_id.asc()).limit(limit)
    return db.execute(stmt).scalars().all()


@router.get(
    "/entities/{entity_id}/liquidity-positions",
    response_model=list[LiquidityPositionResponse],
)
def list_entity_liquidity_positions(
    entity_id: str,
    db: Annotated[Session, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=365)] = 90,
) -> list[LiquidityPosition]:
    return (
        db.execute(
            select(LiquidityPosition)
            .where(LiquidityPosition.entity_id == entity_id)
            .order_by(LiquidityPosition.as_of_date.desc())
            .limit(limit)
        )
        .scalars()
        .all()
    )


@router.get("/entities/{entity_id}/funding-sources", response_model=list[FundingSourceResponse])
def list_entity_funding_sources(
    entity_id: str,
    db: Annotated[Session, Depends(get_db)],
    only_available: bool = False,
) -> list[FundingSource]:
    stmt = select(FundingSource).where(FundingSource.entity_id == entity_id)
    if only_available:
        stmt = stmt.where(FundingSource.is_available.is_(True))
    return db.execute(stmt.order_by(FundingSource.unit_cost.asc())).scalars().all()


@router.get("/entities/{entity_id}/collateral", response_model=list[CollateralRecordResponse])
def list_entity_collateral(
    entity_id: str,
    db: Annotated[Session, Depends(get_db)],
) -> list[CollateralRecord]:
    return (
        db.execute(
            select(CollateralRecord)
            .where(CollateralRecord.entity_id == entity_id)
            .order_by(CollateralRecord.collateral_id.asc())
        )
        .scalars()
        .all()
    )


@router.get("/forecasts", response_model=list[ForecastResultResponse])
def list_forecasts(
    db: Annotated[Session, Depends(get_db)],
    entity_id: str | None = None,
    run_id: str | None = None,
) -> list[ForecastResult]:
    stmt = select(ForecastResult)
    if entity_id:
        stmt = stmt.where(ForecastResult.entity_id == entity_id)
    if run_id:
        stmt = stmt.where(ForecastResult.run_id == run_id)
    return db.execute(stmt.order_by(ForecastResult.forecast_date.asc())).scalars().all()


@router.get("/stress-assessments", response_model=list[StressAssessmentResponse])
def list_stress_assessments(
    db: Annotated[Session, Depends(get_db)],
    entity_id: str | None = None,
    run_id: str | None = None,
) -> list[StressAssessment]:
    stmt = select(StressAssessment)
    if entity_id:
        stmt = stmt.where(StressAssessment.entity_id == entity_id)
    if run_id:
        stmt = stmt.where(StressAssessment.run_id == run_id)
    return db.execute(stmt.order_by(StressAssessment.created_at.desc())).scalars().all()


@router.get("/funding-strategies", response_model=list[FundingStrategyResponse])
def list_funding_strategies(
    db: Annotated[Session, Depends(get_db)],
    entity_id: str | None = None,
    run_id: str | None = None,
) -> list[FundingStrategy]:
    stmt = select(FundingStrategy)
    if entity_id:
        stmt = stmt.where(FundingStrategy.entity_id == entity_id)
    if run_id:
        stmt = stmt.where(FundingStrategy.run_id == run_id)
    return db.execute(stmt.order_by(FundingStrategy.created_at.desc())).scalars().all()


@router.get("/approvals", response_model=list[ApprovalRequestResponse])
def list_approvals(
    db: Annotated[Session, Depends(get_db)],
    entity_id: str | None = None,
    approval_status: str | None = Query(default=None, alias="status"),
) -> list[ApprovalRequest]:
    stmt = select(ApprovalRequest)
    if entity_id:
        stmt = stmt.where(ApprovalRequest.entity_id == entity_id)
    if approval_status:
        stmt = stmt.where(ApprovalRequest.status == approval_status)
    return db.execute(stmt.order_by(ApprovalRequest.created_at.desc())).scalars().all()


@router.get("/treasury-actions", response_model=list[TreasuryActionResponse])
def list_treasury_actions(
    db: Annotated[Session, Depends(get_db)],
    entity_id: str | None = None,
    run_id: str | None = None,
) -> list[TreasuryAction]:
    stmt = select(TreasuryAction)
    if entity_id:
        stmt = stmt.where(TreasuryAction.entity_id == entity_id)
    if run_id:
        stmt = stmt.where(TreasuryAction.run_id == run_id)
    return db.execute(stmt.order_by(TreasuryAction.created_at.desc())).scalars().all()
