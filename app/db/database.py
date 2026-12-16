
from datetime import date, datetime
from pymongo import MongoClient, ReturnDocument

from app.core.config import settings
from app.models.models import (
    User, Transaction, Budget, SavingsGoal,
    Conversation, Message, NotificationPreference
)

COLLECTIONS = {
    User: "users",
    Transaction: "transactions",
    Budget: "budgets",
    SavingsGoal: "goals",
    Conversation: "conversations",
    Message: "messages",
    NotificationPreference: "notification_preferences",
}


def desc(field):
    return (field.name, -1)


def serialize(data):
    result = dict(data)
    for key, value in result.items():
        if isinstance(value, (date, datetime)):
            result[key] = value.isoformat()
    return result


class Query:
    def __init__(self, session, model):
        self.session = session
        self.model = model
        self.predicates = []
        self.sort_fields = []
        self.limit_n = None

    def filter(self, *predicates):
        self.predicates.extend(predicates)
        return self

    def order_by(self, *fields):
        self.sort_fields.extend(fields)
        return self

    def limit(self, n):
        self.limit_n = n
        return self

    def _rows(self):
        collection = COLLECTIONS[self.model]
        documents = self.session[collection].find()
        rows = [
            self.session._doc(self.model, doc)
            for doc in documents
        ]

        for predicate in self.predicates:
            rows = [
                row for row in rows
                if predicate(row.__dict__)
            ]

        for field in reversed(self.sort_fields):
            if isinstance(field, tuple):
                name, direction = field
            else:
                name, direction = field.name, 1

            rows.sort(
                key=lambda row: (
                    getattr(row, name) is not None,
                    getattr(row, name)
                ),
                reverse=(direction == -1)
            )

        if self.limit_n is not None:
            rows = rows[:self.limit_n]

        return rows

    def all(self):
        return self._rows()

    def first(self):
        rows = self.limit(1)._rows()
        return rows[0] if rows else None


class MongoSession:
    def __init__(self):
        self.db = MongoClient(
            settings.database_url,
            serverSelectionTimeoutMS=5000,
        )[settings.database_name]
        self.tracked = {}

    def __getitem__(self, name):
        return self.db[name]

    def query(self, model, *args):
        return Query(self, model)

    def add(self, obj):
        model = type(obj)
        collection = COLLECTIONS[model]

        if getattr(obj, "id", None) is None:
            counter = self.db.counters.find_one_and_update(
                {"_id": collection},
                {"$inc": {"value": 1}},
                upsert=True,
                return_document=ReturnDocument.AFTER
            )
            obj.id = counter["value"]

        self.tracked[(model, obj.id)] = obj

    def commit(self):
        for (model, ident), obj in self.tracked.items():
            collection = self[COLLECTIONS[model]]
            collection.replace_one(
                {"id": ident},
                serialize(obj.__dict__),
                upsert=True
            )

    def refresh(self, obj):
        model = type(obj)
        raw = self[COLLECTIONS[model]].find_one(
            {"id": obj.id}
        )

        if raw:
            updated = self._doc(model, raw)
            obj.__dict__.clear()
            obj.__dict__.update(updated.__dict__)

        return obj

    def delete(self, obj):
        model = type(obj)
        self[COLLECTIONS[model]].delete_one(
            {"id": obj.id}
        )
        self.tracked.pop((model, obj.id), None)

    def get(self, model, ident):
        raw = self[COLLECTIONS[model]].find_one(
            {"id": ident}
        )
        return self._doc(model, raw) if raw else None

    def _doc(self, model, raw):
        data = dict(raw)
        data.pop("_id", None)

        for key in ("transaction_date", "target_date"):
            if isinstance(data.get(key), str):
                data[key] = date.fromisoformat(data[key])

        obj = model(**data)
        self.tracked[(model, obj.id)] = obj
        return obj


def get_db():
    db = MongoSession()
    try:
        yield db
    finally:
        pass
