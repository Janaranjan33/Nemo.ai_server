class Field:
    def __init__(self, name): self.name = name
    def __get__(self, obj, owner): return self if obj is None else obj.__dict__.get(self.name)
    def __set__(self, obj, value): obj.__dict__[self.name] = value
    def __eq__(self, value): return lambda doc: doc.get(self.name) == value

class Document:
    id = Field("id")
    def __init__(self, **values): self.__dict__.update(values)
    def __getattr__(self, name): return None

class User(Document): email = Field("email")
class Transaction(Document): user_id = Field("user_id"); transaction_date = Field("transaction_date"); id = Field("id")
class Budget(Document): user_id = Field("user_id"); category = Field("category"); month = Field("month"); id = Field("id")
class SavingsGoal(Document): user_id = Field("user_id"); id = Field("id")
rows = db.query(Conversation).filter(Conversation.user_id == user.id).order_by(desc(Conversation.id)).all()
class Message(Document): conversation_id = Field("conversation_id"); id = Field("id")
class NotificationPreference(Document): user_id = Field("user_id")
