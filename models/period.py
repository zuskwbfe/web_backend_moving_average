from sqlalchemy import Column, Integer, String, DateTime, ForeignKey
from sqlalchemy.sql import func
from db.base import Base

from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Index

class Period(Base):
    __tablename__ = "periods"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(100), nullable=False)
    description = Column(String(500), nullable=True)
    description_en = Column(String(120), nullable=True)
    status = Column(String(20), nullable=False, default="draft")
    image_url = Column(String(255), nullable=False)
    video_url = Column(String(255), nullable=False)
    order_number = Column(Integer, nullable=True)
    days_count = Column(Integer, nullable=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    published_at = Column(DateTime, nullable=True)
    creator_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    __table_args__ = (Index("ix_periods_days_count", "days_count"),)
