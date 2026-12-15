"""Bodies and views for UC17 · permissions and roles."""

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from app.shared.types import ApiDateTime, text

Reason = text(500)


class ReasonIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: Reason


class GrantIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    max_amount: int | None = Field(None, description="Hạn mức (VND) — chỉ cho REFUND_APPROVE; null = không giới hạn")
    reason: Reason
    expected_updated_at: AwareDatetime | None = Field(
        None, description="updated_at của quyền đã cấp khi quản trị viên mở màn hình; null khi cấp mới")


class RevokeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: Reason
    expected_updated_at: AwareDatetime


class PermissionOut(BaseModel):
    permission_code: str
    description: str | None


class GrantOut(BaseModel):
    permission_code: str
    max_amount: int | None
    updated_at: ApiDateTime


class RoleOut(BaseModel):
    role_id: int
    role_name: str
    description: str | None
    grants: list[GrantOut]


class AccountOut(BaseModel):
    staff_id: int
    full_name: str
    email: str
    is_active: bool
    roles: list[str]
