from app.database.models import Conversation,SupportTicket

def customer_history(db,customer_id):
    return {'summaries':[c.summary for c in db.query(Conversation).filter_by(customer_id=customer_id).all() if c.summary], 'previous_issues':[{'subject':t.subject,'status':t.status} for t in db.query(SupportTicket).filter_by(customer_id=customer_id).all()]}
