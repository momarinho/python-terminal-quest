from pydantic import BaseModel, ConfigDict


class SubscriptionDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    plan: str
    active: bool


class CustomerDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    name: str
    subscriptions: list[SubscriptionDTO] = []


class OrderItemDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    sku: str
    qty: int


class OrderSummaryDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    customer_email: str
    customer_name: str
    status: str
    items: list[OrderItemDTO] = []
