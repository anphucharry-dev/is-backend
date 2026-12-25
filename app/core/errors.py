from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field


class AppError(Exception):
    """A business error returned to the client as {"error": {code, message, details}}."""

    status_code = 400

    def __init__(self, code: str, message: str, details: Any = None, status_code: int | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details
        if status_code is not None:
            self.status_code = status_code


class NotFound(AppError):
    status_code = 404


class Unauthorized(AppError):
    status_code = 401


class Forbidden(AppError):
    status_code = 403


class Conflict(AppError):
    status_code = 409


class Invalid(AppError):
    status_code = 422


# Every error.code the API returns, with its HTTP status and a sample message for the OpenAPI docs.
# tests/unit/test_openapi_errors.py checks this against every raise site in app/.
ERROR_CODES: dict[str, tuple[int, str]] = {
    # authentication (app/modules/auth)
    "NOT_AUTHENTICATED": (401, "Bạn cần đăng nhập."),
    "INVALID_TOKEN": (401, "Phiên đăng nhập không hợp lệ hoặc đã hết hạn."),
    "INVALID_CREDENTIALS": (401, "Email hoặc mật khẩu không đúng."),
    "WRONG_ACCOUNT_KIND": (403, "Tài khoản này không dùng được chức năng này."),
    "ACCOUNT_LOCKED": (403, "Tài khoản đã bị khóa."),
    "ACCOUNT_INACTIVE": (403, "Tài khoản nhân viên đã ngừng hoạt động."),
    "PERMISSION_DENIED": (403, "Bạn không có quyền thực hiện thao tác này."),
    # UC11 buyer account
    "WRONG_PASSWORD": (403, "Mật khẩu hiện tại không đúng."),
    "EMAIL_TAKEN": (409, "Email đã được dùng cho một tài khoản khác."),
    "ADDRESS_NOT_FOUND": (404, "Không tìm thấy địa chỉ."),
    "ADDRESS_IN_USE": (409, "Địa chỉ đã được dùng để báo phí giao hàng nên không xóa được."),
    # UC01 seller side
    "SHOP_NAME_TAKEN": (409, "Tên shop đã có người dùng."),
    "ACCOUNT_TAKEN": (409, "Email hoặc tên shop vừa được đăng ký."),
    "UNKNOWN_DOCUMENT_TYPE": (422, "Loại giấy tờ không tồn tại."),
    "WRONG_DOCUMENT_KIND": (422, "Loại giấy tờ không đúng chỗ: giấy nhà bán nộp trong hồ sơ, giấy sản phẩm gắn vào phiên bản."),
    "EXPIRY_REQUIRED": (422, "Loại giấy này cần ngày hết hạn."),
    "EXPIRY_BEFORE_ISSUE": (422, "Ngày hết hạn trước ngày cấp."),
    "BAD_FILE_INDEX": (422, "Không có tệp tương ứng với giấy tờ."),
    "UNKNOWN_CATEGORY": (422, "Danh mục không tồn tại."),
    "BAD_FILE_TYPE": (422, "Chỉ nhận tệp PDF, JPG, PNG hoặc WEBP."),
    "BAD_FILE_SIZE": (422, "Tệp rỗng hoặc lớn hơn 10 MB."),
    "BAD_IMAGE": (422, "Không đọc được ảnh, hãy thử ảnh khác."),
    # UC01 moderator side
    "APPLICATION_NOT_FOUND": (404, "Không tìm thấy hồ sơ."),
    "APPLICATION_NOT_PENDING": (409, "Hồ sơ này không còn chờ xét; hãy mở vòng hồ sơ hiện tại."),
    "MISSING_MANDATORY_DOCUMENTS": (409, "Chưa có đủ giấy tờ bắt buộc hợp lệ, còn hạn."),
    "TAX_CODE_TAKEN": (409, "Mã số thuế đã thuộc về một nhà bán khác."),
    "SCOPE_DECISION_REQUIRED": (422, "Cần quyết định cấp hoặc từ chối cho đúng từng danh mục nhà bán xin."),
    "NO_CATEGORY_GRANTED": (422, "Duyệt hồ sơ cần cấp ít nhất một danh mục."),
    "SCOPES_ONLY_ON_APPROVE": (422, "Chỉ cấp phạm vi danh mục khi duyệt."),
    "SCOPE_REASON_REQUIRED": (422, "Danh mục chưa cấp cần có lý do."),
    "DECISION_REASON_REQUIRED": (422, "Cần ghi chú gửi người bán, hoặc lý do ở ít nhất một danh mục."),
    "CATEGORY_ALREADY_GRANTED": (422, "Danh mục đã cấp cho cửa hàng thì giữ nguyên, không từ chối ở hồ sơ mới."),
    "DOCUMENT_NOT_FOUND": (404, "Không tìm thấy giấy tờ."),
    "DOCUMENT_ALREADY_CHECKED": (409, "Giấy tờ này đã được kiểm tra."),
    "DOCUMENT_EXPIRED": (409, "Giấy tờ đã hết hạn, không thể xác nhận hợp lệ."),
    # document file download
    "FILE_NOT_FOUND": (404, "Không tìm thấy tệp."),
    # UC02 seller side
    "SELLER_SUSPENDED": (403, "Shop đang bị đình chỉ: chỉ được xem, không được thay đổi sản phẩm."),
    "PRODUCT_NOT_FOUND": (404, "Không tìm thấy sản phẩm."),
    "VERSION_NOT_FOUND": (404, "Không tìm thấy phiên bản sản phẩm."),
    "IMAGE_NOT_FOUND": (404, "Không tìm thấy ảnh nhãn."),
    "UNKNOWN_AVOID_ITEM": (422, "Nguyên liệu cần tránh không tồn tại hoặc đã ngừng dùng."),
    "DRAFT_EXISTS": (409, "Sản phẩm đã có một bản nháp; hãy sửa bản nháp đó."),
    "VERSION_NOT_WITHDRAWABLE": (409, "Bản này không còn chờ duyệt (đã có kết quả hoặc đã được rút lại) nên không rút lại được."),
    "VERSION_WITHDRAWN": (409, "Người bán đã rút lại bản này để sửa nên không cần duyệt nữa."),
    "CATEGORY_LOCKED_APPROVED": (409, "Sản phẩm đã từng được duyệt nên không đổi được ngành hàng. Hãy tạo sản phẩm mới ở đúng ngành hàng."),
    "CATEGORY_LOCKED_PENDING": (409, "Sản phẩm đang chờ duyệt nên chưa đổi được ngành hàng. Hãy bấm “Rút lại để sửa” trước."),
    "VERSION_NOT_DRAFT": (409, "Chỉ sửa hoặc nộp được phiên bản đang là bản nháp."),
    "SELLER_NOT_ACTIVE": (409, "Shop chưa được quyền bán (trạng thái khác ACTIVE)."),
    "CATEGORY_NOT_GRANTED": (409, "Danh mục của sản phẩm chưa được cấp trong phạm vi bán hiện tại của shop."),
    "MISSING_LABEL_PHOTOS": (422, "Cần ít nhất ảnh mặt trước (FRONT) và ảnh thành phần (INGREDIENTS)."),
    "MISSING_AVOID_DECLARATIONS": (422, "Chưa khai báo đủ các nguyên liệu cần tránh bắt buộc."),
    # UC02 moderator side
    "VERSION_NOT_PENDING": (409, "Phiên bản này không còn chờ duyệt; hãy mở phiên bản hiện tại."),
    "VEGAN_ANIMAL_PRESENT": (409, "Sản phẩm khai thuần chay nhưng có nguyên liệu động vật ở trạng thái PRESENT."),
    "UNKNOWN_NOTE_FIELD": (422, "Ghi chú gắn với một ô không có trong bản khai báo."),
    # UC04 price and batch
    "BATCH_NOT_FOUND": (404, "Không tìm thấy lô hàng."),
    "BATCH_QUANTITY_CHANGED": (409, "Tồn kho của lô vừa thay đổi (có đơn vừa giao), hãy xem lại số lượng rồi lưu."),
    "BATCH_IN_USE": (409, "Lô này đã có trong đơn hàng nên không sửa được mã lô và hạn dùng. Hãy nhập lô mới nếu cần."),
    "BATCH_CODE_TAKEN": (409, "Mã lô đã có ở sản phẩm này."),
    "QUANTITY_BELOW_RESERVED": (409, "Số lượng tồn không được thấp hơn số lượng đã giữ cho đơn hàng."),
    # cart, quotes and orders (app/modules/orders)
    "CART_ITEM_NOT_FOUND": (404, "Sản phẩm này không có trong giỏ hàng."),
    "PRODUCT_NOT_PURCHASABLE": (409, "Sản phẩm hiện không mua được."),
    "INSUFFICIENT_STOCK": (409, "Không đủ hàng cho số lượng yêu cầu."),
    "CART_EMPTY": (422, "Giỏ hàng đang trống."),
    "SHOP_NOT_IN_CART": (422, "Có cửa hàng được chọn cách nhận hàng nhưng không có trong giỏ."),
    "CART_HAS_UNAVAILABLE_ITEMS": (409, "Có sản phẩm trong giỏ không còn mua được, vui lòng sửa giỏ hàng."),
    "PRICE_CHANGED": (409, "Giá đã thay đổi, vui lòng xác nhận lại giá."),
    "QUOTE_REQUIRED": (409, "Cần lấy lại phí giao hàng cho giỏ hàng và địa chỉ này."),
    "REQUEST_KEY_TAKEN": (409, "Mã yêu cầu đã được dùng."),
    "ORDER_NOT_FOUND": (404, "Không tìm thấy đơn hàng."),
    # online payment (app/modules/payments)
    "NOT_ONLINE_ORDER": (409, "Đơn này thanh toán khi nhận hàng (COD), không thanh toán online."),
    "PAYMENT_EXISTS": (409, "Đơn đã có một giao dịch thanh toán đang xử lý hoặc đã thành công."),
    "PAYMENT_WINDOW_CLOSED": (409, "Đã quá 30 phút kể từ lúc đặt hoặc đơn đã hủy, không thanh toán được nữa."),
    "PAYMENT_NOT_FOUND": (404, "Không tìm thấy giao dịch thanh toán."),
    "INVALID_SIGNATURE": (401, "Chữ ký của cổng thanh toán không hợp lệ."),
    "NOTHING_TO_PAY": (409, "Mọi đơn của shop trong đơn hàng này đã hủy hoặc bị từ chối, không còn gì để thanh toán."),
    # fulfilment, cancellation and tracking (app/modules/orders/fulfilment.py)
    "SHOP_ORDER_NOT_FOUND": (404, "Không tìm thấy đơn của shop."),
    "SHOP_ORDER_STATUS_CONFLICT": (409, "Trạng thái hiện tại của đơn không cho phép thao tác này."),
    "PAYMENT_NOT_CONFIRMED": (409, "Đơn thanh toán online chưa được xác nhận đã trả tiền."),
    "SHIPMENT_EXISTS": (409, "Đơn này đã có vận đơn đang hiệu lực."),
    # PICKUP (nhận tại cửa hàng), merge/integration
    "PICKUP_NO_SHIPMENT": (409, "Đơn nhận tại cửa hàng không tạo vận đơn."),
    "NOT_PICKUP_ORDER": (409, "Đơn này giao tận nơi, không xác nhận nhận tại cửa hàng."),
    "PICKUP_CODE_INVALID": (422, "Mã nhận hàng không đúng."),
    "SHIPMENT_NOT_FOUND": (404, "Không tìm thấy vận đơn."),
    "MILESTONE_EXISTS": (409, "Mốc giao hàng này đã được ghi."),
    "INVALID_MILESTONE": (409, "Mốc giao hàng không hợp lệ với trạng thái hiện tại của vận đơn."),
    "INVALID_EVENT_TIME": (422, "Thời điểm của mốc không được ở tương lai hoặc trước mốc trước đó."),
    "CANCEL_NOT_ALLOWED": (409, "Đơn ở trạng thái này không hủy được; sau khi nhận hàng có thể khiếu nại."),
    # reviews and complaints (app/modules/reviews, app/modules/complaints)
    "ORDER_LINE_NOT_FOUND": (404, "Không tìm thấy dòng hàng."),
    "SHOP_ORDER_NOT_COMPLETED": (409, "Chỉ đánh giá được sản phẩm của đơn đã hoàn tất."),
    "REVIEW_EXISTS": (409, "Dòng hàng này đã được đánh giá."),
    "COMPLAINT_NOT_FOUND": (404, "Không tìm thấy khiếu nại."),
    "COMPLAINT_NOT_ALLOWED": (409, "Đơn ở trạng thái này chưa khiếu nại được (cần đã giao; chưa nhận hàng chỉ khiếu nại sau ngày hẹn giao)."),
    "COMPLAINT_EXISTS": (409, "Đơn (dòng hàng) này đã có một khiếu nại chưa kết thúc."),
    "COMPLAINT_STATUS_CONFLICT": (409, "Trạng thái hiện tại của khiếu nại không cho phép thao tác này."),
    "COMPLAINT_ALREADY_ANSWERED": (409, "Cửa hàng đã trả lời khiếu nại này; mỗi khiếu nại chỉ trả lời một lần."),
    "COMPLAINT_ASSIGNED": (409, "Khiếu nại đã được nhân viên khác nhận."),
    "COMPLAINT_NOT_WAITING": (409, "Khiếu nại này không còn chờ biện pháp: đã có đề xuất, đã ghi là không cần, hoặc chưa được kết luận là đúng."),
    "NOT_ASSIGNEE": (409, "Chỉ nhân viên đang phụ trách khiếu nại này mới thao tác được."),
    "TOO_MANY_FILES": (422, "Mỗi lần gửi tối đa 5 tệp."),
    "EVIDENCE_NOT_FOUND": (404, "Không tìm thấy tệp bằng chứng."),
    # refunds, reconciliation and measures (app/modules/refunds, payments/reconcile, measures)
    "REFUND_NOT_FOUND": (404, "Không tìm thấy yêu cầu hoàn tiền."),
    "REFUND_STATUS_CONFLICT": (409, "Trạng thái hiện tại của yêu cầu hoàn tiền không cho phép thao tác này."),
    "REFUND_EXCEEDS_COLLECTED": (409, "Số tiền hoàn vượt quá số tiền đã thu của đơn shop này trừ các khoản đã hoàn."),
    "PAYMENT_NOT_RECONCILABLE": (409, "Giao dịch này không ở trạng thái cần kiểm tra."),
    "DUPLICATE_PAYMENT": (409, "Đơn đã có một khoản thanh toán thành công khác; chỉ đánh dấu thất bại và hoàn tiền ở cổng thanh toán."),
    "MEASURE_NOT_FOUND": (404, "Không tìm thấy biện pháp."),
    "MEASURE_STATUS_CONFLICT": (409, "Trạng thái hiện tại của biện pháp không cho phép thao tác này."),
    "CASE_PRODUCT_MISMATCH": (409, "Sản phẩm này không có trong đơn hàng của khiếu nại."),
    "MEASURE_EXISTS": (409, "Sản phẩm hoặc lô này đã có một biện pháp đang hiệu lực hoặc chờ quyết định."),
    # permissions, criteria, selling rights and reports (app/modules/rbac, criteria, selling, reports)
    "STALE_VERSION": (409, "Dữ liệu đã được người khác thay đổi sau khi bạn mở; hãy mở lại bản hiện tại và xem lại."),
    "ROLE_NOT_FOUND": (404, "Không tìm thấy vai trò."),
    "PERMISSION_NOT_FOUND": (404, "Không tìm thấy quyền."),
    "GRANT_NOT_FOUND": (404, "Vai trò này chưa được cấp quyền đó."),
    "STAFF_NOT_FOUND": (404, "Không tìm thấy nhân viên."),
    "LIMIT_NOT_APPLICABLE": (422, "Chỉ quyền duyệt hoàn tiền (REFUND_APPROVE) có hạn mức, và hạn mức phải lớn hơn 0."),
    "ROLE_ASSIGNMENT_CONFLICT": (409, "Nhân viên đã có vai trò này, hoặc không có vai trò này để thu hồi."),
    "LAST_PERMISSION_MANAGER": (409, "Thay đổi này sẽ khiến không còn nhân viên đang hoạt động nào giữ quyền phân quyền (PERMISSION_MANAGE)."),
    "DOCUMENT_TYPE_NOT_FOUND": (404, "Không tìm thấy loại giấy tờ."),
    "DOCUMENT_TYPE_NAME_TAKEN": (409, "Tên loại giấy tờ đã tồn tại."),
    "DOCUMENT_TYPE_REQUIREMENT_INVALID": (422, "Giấy tờ của sản phẩm được yêu cầu theo từng nhóm hàng, không theo loại hình người bán."),
    "DOCUMENT_TYPE_NOT_FOR_PRODUCTS": (422, "Chỉ loại giấy tờ dành cho sản phẩm mới đặt làm giấy tờ yêu cầu theo danh mục."),
    "REQUIRED_DOCUMENT_NOT_FOUND": (404, "Danh mục này chưa yêu cầu loại giấy tờ đó."),
    "AVOID_ITEM_NOT_FOUND": (404, "Không tìm thấy nguyên liệu cần tránh."),
    "AVOID_ITEM_NAME_TAKEN": (409, "Tên nguyên liệu đã tồn tại."),
    "IMPACT_CONFIRM_REQUIRED": (409, "Thay đổi này làm một số sản phẩm đã duyệt rời khỏi bộ lọc thuần chay / tránh nguyên liệu; hãy xem số sản phẩm rồi xác nhận để áp dụng."),
    "SELLER_NOT_FOUND": (404, "Không tìm thấy nhà bán."),
    "SELLER_STATUS_CONFLICT": (409, "Trạng thái bán hiện tại của nhà bán không cho phép thao tác này."),
    "RESTORE_NOT_ELIGIBLE": (409, "Nhà bán chưa đủ giấy tờ bắt buộc hợp lệ, còn hạn để khôi phục."),
    "INVALID_PERIOD": (422, "Khoảng thời gian không hợp lệ: ngày kết thúc phải sau ngày bắt đầu và không quá 366 ngày."),
    # blog (app/modules/blog, backend-fix)
    "BLOG_POST_NOT_FOUND": (404, "Không tìm thấy bài viết."),
    "BLOG_SLUG_TAKEN": (409, "Đường dẫn bài viết (slug) đã tồn tại."),
}

# Errors of the auth dependencies in app/modules/auth/deps.py, per account kind.
AUTH_BUYER = ("NOT_AUTHENTICATED", "INVALID_TOKEN", "WRONG_ACCOUNT_KIND", "ACCOUNT_LOCKED")
AUTH_SELLER = ("NOT_AUTHENTICATED", "INVALID_TOKEN", "WRONG_ACCOUNT_KIND")
AUTH_STAFF = ("NOT_AUTHENTICATED", "INVALID_TOKEN", "WRONG_ACCOUNT_KIND", "ACCOUNT_INACTIVE")
VALIDATION = "VALIDATION_ERROR"  # request body/params rejected by pydantic; details lists the fields
_VALIDATION_MESSAGE = "Dữ liệu chưa hợp lệ, vui lòng sửa các trường được nêu."
_STATUS_TITLE = {401: "Chưa đăng nhập hoặc phiên không hợp lệ", 403: "Không được phép", 404: "Không tìm thấy",
                 409: "Xung đột với trạng thái hiện tại", 422: "Dữ liệu không hợp lệ"}


class ErrorBody(BaseModel):
    code: str = Field(description="Mã lỗi ổn định để client xử lý; xem danh sách trong mô tả của từng response.")
    message: str = Field(description="Thông báo tiếng Việt cho người dùng.")
    details: Any = Field(None, description="Chi tiết tùy mã lỗi (vd. danh sách trường sai, giấy tờ còn thiếu).")


class ErrorOut(BaseModel):
    error: ErrorBody


def error_responses(*codes: str) -> dict[int | str, dict[str, Any]]:
    """OpenAPI `responses` for a route: one entry per HTTP status, listing its error codes,
    each with an example. Pass VALIDATION for routes that take a body or parameters."""
    by_status: dict[int, list[str]] = {}
    for code in dict.fromkeys(codes):
        status = 422 if code == VALIDATION else ERROR_CODES[code][0]
        by_status.setdefault(status, []).append(code)
    responses: dict[int | str, dict[str, Any]] = {}
    for status in sorted(by_status):
        examples = {}
        for code in by_status[status]:
            message = _VALIDATION_MESSAGE if code == VALIDATION else ERROR_CODES[code][1]
            details = [{"field": "email", "message": "value is not a valid email address"}] if code == VALIDATION else None
            examples[code] = {"summary": message, "value": {"error": {"code": code, "message": message, "details": details}}}
        listing = "\n".join(f"- `{c}`: {examples[c]['summary']}" for c in by_status[status])
        responses[status] = {"model": ErrorOut, "description": f"{_STATUS_TITLE[status]}. Mã lỗi:\n{listing}",
                             "content": {"application/json": {"examples": examples}}}
    return responses


def declared_error_codes(spec: dict, path: str, method: str) -> dict[int, set[str]]:
    """Error codes an OpenAPI spec declares for one operation, by HTTP status."""
    op = spec["paths"][path][method.lower()]
    return {int(s): set(r.get("content", {}).get("application/json", {}).get("examples", {}))
            for s, r in op.get("responses", {}).items() if s.startswith("4")}


def _body(code: str, message: str, details: Any = None) -> dict:
    return {"error": {"code": code, "message": message, "details": details}}


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError):
        return JSONResponse(status_code=exc.status_code, content=_body(exc.code, exc.message, exc.details))

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError):
        # UC11 alt flow: "name the fields to correct"
        fields = [
            {"field": ".".join(str(p) for p in err["loc"] if p != "body"), "message": err["msg"]}
            for err in exc.errors()
        ]
        return JSONResponse(status_code=422, content=_body(VALIDATION, _VALIDATION_MESSAGE, fields))
