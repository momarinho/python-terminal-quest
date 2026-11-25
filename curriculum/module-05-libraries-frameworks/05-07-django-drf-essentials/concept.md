# Django & DRF Essentials — Serializers, APIView & Zero-N+1 QuerySets

While Flask gives you minimal routing and FastAPI pairs natively with Pydantic v2 + SQLAlchemy 2.0, **Django + Django REST Framework (DRF)** dominates batteries-included Python monoliths (built-in ORM, migrations, Admin, auth, and Serializers).

## Django/DRF vs. FastAPI + SQLAlchemy 2.0

| Concern | Django + DRF | FastAPI + SQLAlchemy 2.0 |
|---|---|---|
| Validation & Output DTO | `serializers.Serializer` / `ModelSerializer` | Pydantic v2 `BaseModel` |
| Endpoint Handler | `APIView` / `ViewSet` | `@app.get` / `APIRouter` |
| Eager-load ForeignKey (1:1/N:1) | `.select_related("parent")` | `joinedload(Child.parent)` |
| Eager-load Reverse/M2M (1:N) | `.prefetch_related("items")` | `selectinload(Parent.items)` |

## Preventing Silent N+1 Queries in DRF

If a serializer accesses `source="department.title"` on 20 employees without `select_related("department")`, Django fires **21 SQL queries** (`1 + N`). Wrapping the QuerySet with `.select_related("department")` performs a single SQL `JOIN`:

```python
from rest_framework import serializers, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

class EmployeeSerializer(serializers.ModelSerializer):
    department_name = serializers.CharField(source="department.name", read_only=True)
    department_id = serializers.PrimaryKeyRelatedField(
        queryset=Department.objects.all(), source="department", write_only=True
    )

    def validate_salary_cents(self, value: int) -> int:
        if value <= 0:
            raise serializers.ValidationError("salary_cents must be positive")
        return value

class EmployeeListCreateView(APIView):
    def get(self, request: Request) -> Response:
        rows = Employee.objects.select_related("department").order_by("id")
        return Response(EmployeeSerializer(rows, many=True).data)

    def post(self, request: Request) -> Response:
        ser = EmployeeSerializer(data=request.data)
        if not ser.is_valid():
            return Response(ser.errors, status=status.HTTP_400_BAD_REQUEST)
        ser.save()
        return Response(ser.data, status=status.HTTP_201_CREATED)
```

Use `django.test.utils.CaptureQueriesContext(connection)` in tests to enforce a hard SQL query budget!

### Challenge
1. **`serializers.py` -> `BookSerializer`**: implement `validate_price_cents(self, value)` (reject `<= 0` with `serializers.ValidationError`) and `validate_isbn(self, value)` (normalize `cleaned = value.replace("-", "").strip()`, reject `len(cleaned) < 10` with `serializers.ValidationError`, and return `cleaned`!).
2. **`views.py` -> `BookListCreateView`**: implement `get` (`Book.objects.select_related("author").order_by("id")` serialized with `many=True`) and `post` (validate `BookSerializer(data=request.data)`, save + return `HTTP_201_CREATED`, or return `ser.errors` with `HTTP_400_BAD_REQUEST`).
