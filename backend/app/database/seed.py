from datetime import timedelta
from .connection import Base,engine,SessionLocal
from .models import *
from app.services.auth_service import hash_password

def seed():
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        if db.query(User).first(): return
        alice=Customer(name='Aarav Sharma',email='aarav@example.com',preferences={'language':'English'})
        maya=Customer(name='Maya Rao',email='maya@example.com',preferences={})
        db.add_all([alice,maya]);db.flush()
        db.add_all([User(email='admin@supportbot.local',password_hash=hash_password('AdminDemo123!'),role='admin'),User(email='aarav@example.com',password_hash=hash_password('Customer123!'),role='customer',customer_id=alice.id),User(email='maya@example.com',password_hash=hash_password('Customer123!'),role='customer',customer_id=maya.id)])
        products=[Product(name='WavePro Wireless Headphones',description='Bluetooth 5.3, 35-hour battery, active noise cancellation',category='Audio',price=4499,stock=24,sku='AUD-001'),Product(name='BassLite Wireless Headphones',description='Bluetooth 5.2, 28-hour battery, lightweight over-ear design',category='Audio',price=2999,stock=17,sku='AUD-002'),Product(name='NovaBook 14 Laptop',description='14 inch ultrabook, 16GB RAM, 512GB SSD',category='Laptops',price=59990,stock=7,sku='LAP-001'),Product(name='TravelCharge 65W Adapter',description='USB-C GaN travel adapter with dual output',category='Accessories',price=1999,stock=33,sku='ACC-001')]
        db.add_all(products);db.flush()
        o1=Order(order_number='ORD1001',customer_id=alice.id,status='shipped',tracking_number='DEMO-TRACK-8294',carrier='DemoShip',placed_at=now()-timedelta(days=3))
        o2=Order(order_number='ORD1002',customer_id=alice.id,status='delivered',tracking_number='DEMO-TRACK-7771',carrier='DemoShip',placed_at=now()-timedelta(days=9),delivered_at=now()-timedelta(days=5))
        o3=Order(order_number='ORD2001',customer_id=maya.id,status='processing',placed_at=now()-timedelta(days=1))
        db.add_all([o1,o2,o3]);db.flush()
        db.add_all([OrderItem(order_id=o1.id,product_id=products[0].id,unit_price=4499,quantity=1),OrderItem(order_id=o2.id,product_id=products[2].id,unit_price=59990,quantity=1),OrderItem(order_id=o3.id,product_id=products[1].id,unit_price=2999,quantity=1)])
        db.add(KnowledgeDocument(filename='demo-return-policy.txt',content='DEMO STORE POLICY: Returns may be requested within 7 calendar days after delivery when an item is unused and in original packaging. Final eligibility is subject to inspection. To request a return, provide the order number and reason. Refunds are initiated after inspection and may take 5 to 7 business days. These terms are only for the seeded demonstration store.',chunks=1))
        db.add(KnowledgeDocument(filename='demo-troubleshooting.txt',content='DEMO HEADPHONE GUIDE: If headphones do not connect, charge them for 20 minutes, turn Bluetooth off and on, remove the old pairing on the phone and pair again. To reset WavePro, hold power for 10 seconds. Contact support if the issue persists.',chunks=1))
        db.commit()
        # Index seeded policies into Chroma when enabled and available.
        if __import__('os').getenv('RAG_BACKEND','chroma')=='chroma':
            from app.rag.retriever import index_document
            for doc in db.query(KnowledgeDocument):
                doc.chunks=index_document(doc)
            db.commit()
if __name__=='__main__':seed();print('Database seeded (demo accounts).')
