from pymongo import MongoClient, ReturnDocument
from app.core.config import settings
from app.models.models import User, Transaction, Budget, SavingsGoal, Conversation, Message, NotificationPreference

COLLECTIONS = {User: "users", Transaction: "transactions", Budget: "budgets", SavingsGoal: "goals", Conversation: "conversations", Message: "messages", NotificationPreference: "notification_preferences"}

class Query:
    def __init__(self, session, model): self.session, self.model, self.predicates, self.limit_n = session, model, [], None
    def filter(self, *predicates): self.predicates += list(predicates); return self
    def order_by(self, *args): return self
    def limit(self, n): self.limit_n = n; return self
    def _rows(self):
        rows = [self.session._doc(self.model, x) for x in self.session[COLLECTIONS[self.model]].find()]
        for predicate in self.predicates: rows = [x for x in rows if predicate(x.__dict__)]
        return rows[:self.limit_n] if self.limit_n else rows
    def all(self): return self._rows()
    def first(self):
        rows = self._rows(); return rows[0] if rows else None

class MongoSession:
    def __init__(self): self.db = client[settings.database_name]
    def __getitem__(self, name): return self.db[name]
    def query(self, model, *args): return Query(self, model)
    def add(self, obj):
        if getattr(obj, "id", None) is None:
            counter = self.db.counters.find_one_and_update({"_id": COLLECTIONS[type(obj)]}, {"$inc": {"value": 1}}, upsert=True, return_document=ReturnDocument.AFTER)
            obj.id = counter["value"]
        data = dict(obj.__dict__)
        for key, value in list(data.items()):
            if hasattr(value, "isoformat"): data[key] = value.isoformat()
        self[COLLECTIONS[type(obj)]].replace_one({"id": obj.id}, data, upsert=True)
    def commit(self): pass
    def refresh(self, obj): return obj
    def delete(self, obj): self[COLLECTIONS[type(obj)]].delete_one({"id": obj.id})
    def get(self, model, ident):
        raw = self[COLLECTIONS[model]].find_one({"id": ident}); return self._doc(model, raw) if raw else None
    def _doc(self, model, raw):
        raw = dict(raw); raw.pop("_id", None)
        from datetime import date
        for key in ("transaction_date", "target_date"):
            if isinstance(raw.get(key), str): raw[key] = date.fromisoformat(raw[key])
        return model(**raw)

client = MongoClient(settings.database_url, serverSelectionTimeoutMS=3000)
def get_db(): yield MongoSession()
