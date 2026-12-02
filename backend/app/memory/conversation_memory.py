from app.database.models import Message

def recent_messages(db,conversation_id,limit=18):
    return db.query(Message).filter_by(conversation_id=conversation_id).order_by(Message.id.desc()).limit(limit).all()[::-1]
