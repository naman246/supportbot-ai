from datetime import datetime, timezone
from sqlalchemy import String, Integer, Float, Boolean, DateTime, ForeignKey, Text, JSON, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .connection import Base

def now(): return datetime.now(timezone.utc)
class User(Base):
    __tablename__='users'
    id: Mapped[int]=mapped_column(primary_key=True)
    email: Mapped[str]=mapped_column(String(200),unique=True,index=True)
    password_hash: Mapped[str]=mapped_column(String(300))
    role: Mapped[str]=mapped_column(String(20),default='customer')
    customer_id: Mapped[int|None]=mapped_column(ForeignKey('customers.id'),nullable=True)
class Customer(Base):
    __tablename__='customers'
    id: Mapped[int]=mapped_column(primary_key=True)
    name: Mapped[str]=mapped_column(String(120))
    email: Mapped[str]=mapped_column(String(200),unique=True)
    preferences: Mapped[dict]=mapped_column(JSON,default=dict)
class Product(Base):
    __tablename__='products'
    id: Mapped[int]=mapped_column(primary_key=True)
    name: Mapped[str]=mapped_column(String(200),index=True)
    description: Mapped[str]=mapped_column(Text,default='')
    category: Mapped[str]=mapped_column(String(100),default='')
    price: Mapped[float]=mapped_column(Float)
    stock: Mapped[int]=mapped_column(Integer,default=0)
    sku: Mapped[str]=mapped_column(String(80),unique=True)
class Order(Base):
    __tablename__='orders'
    id: Mapped[int]=mapped_column(primary_key=True)
    order_number: Mapped[str]=mapped_column(String(50),unique=True,index=True)
    customer_id: Mapped[int]=mapped_column(ForeignKey('customers.id'),index=True)
    status: Mapped[str]=mapped_column(String(50),default='processing')
    tracking_number: Mapped[str|None]=mapped_column(String(100),nullable=True)
    carrier: Mapped[str|None]=mapped_column(String(100),nullable=True)
    placed_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    delivered_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    items: Mapped[list['OrderItem']]=relationship(back_populates='order',cascade='all,delete-orphan')
class OrderItem(Base):
    __tablename__='order_items'
    id: Mapped[int]=mapped_column(primary_key=True)
    order_id: Mapped[int]=mapped_column(ForeignKey('orders.id'))
    product_id: Mapped[int]=mapped_column(ForeignKey('products.id'))
    quantity: Mapped[int]=mapped_column(Integer,default=1)
    unit_price: Mapped[float]=mapped_column(Float)
    order: Mapped[Order]=relationship(back_populates='items')
class Conversation(Base):
    __tablename__='conversations'
    id: Mapped[int]=mapped_column(primary_key=True)
    customer_id: Mapped[int]=mapped_column(ForeignKey('customers.id'),index=True)
    status: Mapped[str]=mapped_column(String(30),default='open')
    summary: Mapped[str]=mapped_column(Text,default='')
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
class Message(Base):
    __tablename__='messages'
    id: Mapped[int]=mapped_column(primary_key=True)
    conversation_id: Mapped[int]=mapped_column(ForeignKey('conversations.id'),index=True)
    role: Mapped[str]=mapped_column(String(20))
    content: Mapped[str]=mapped_column(Text)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
class SupportTicket(Base):
    __tablename__='support_tickets'
    id: Mapped[int]=mapped_column(primary_key=True)
    customer_id: Mapped[int]=mapped_column(ForeignKey('customers.id'),index=True)
    conversation_id: Mapped[int|None]=mapped_column(ForeignKey('conversations.id'),nullable=True)
    subject: Mapped[str]=mapped_column(String(200))
    description: Mapped[str]=mapped_column(Text,default='')
    priority: Mapped[str]=mapped_column(String(20),default='medium')
    status: Mapped[str]=mapped_column(String(30),default='open')
    assigned_to: Mapped[str|None]=mapped_column(String(200),nullable=True)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
class KnowledgeDocument(Base):
    __tablename__='knowledge_documents'
    id: Mapped[int]=mapped_column(primary_key=True)
    filename: Mapped[str]=mapped_column(String(240))
    content: Mapped[str]=mapped_column(Text)
    status: Mapped[str]=mapped_column(String(30),default='indexed')
    chunks: Mapped[int]=mapped_column(Integer,default=0)
    uploaded_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
class ToolExecutionLog(Base):
    __tablename__='tool_execution_logs'
    id: Mapped[int]=mapped_column(primary_key=True)
    conversation_id: Mapped[int]=mapped_column(ForeignKey('conversations.id'),index=True)
    name: Mapped[str]=mapped_column(String(100))
    status: Mapped[str]=mapped_column(String(20))
    result: Mapped[str]=mapped_column(Text,default='')
    duration_ms: Mapped[float]=mapped_column(Float,default=0)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
class AgentSession(Base):
    __tablename__='agent_sessions'
    id: Mapped[int]=mapped_column(primary_key=True)
    conversation_id: Mapped[int]=mapped_column(ForeignKey('conversations.id'),unique=True)
    customer_id: Mapped[int]=mapped_column(ForeignKey('customers.id'))
    pending_action: Mapped[dict|None]=mapped_column(JSON,nullable=True)
    updated_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
