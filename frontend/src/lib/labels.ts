/** Vietnamese labels for status codes. A code without a label is shown as the code, never hidden. */
export const pick = (map: Record<string, string>) => (code: string) => map[code] ?? code

export const shopOrderStatus = pick({
  PLACED: 'Chờ cửa hàng nhận đơn',
  ACCEPTED: 'Cửa hàng đã nhận đơn',
  REJECTED: 'Cửa hàng từ chối',
  SHIPPING: 'Đang giao',
  DELIVERED: 'Đã giao',
  COMPLETED: 'Hoàn tất',
  CANCEL_PENDING: 'Đang chờ hủy',
  CANCELLED: 'Đã hủy',
})
export const milestone = pick({
  PICKED_UP: 'Đã lấy hàng',
  IN_TRANSIT: 'Đang vận chuyển',
  DELIVERED: 'Đã giao hàng',
  FAILED: 'Giao không thành công',
  CANCELLED: 'Đã hủy vận đơn',
})
export const paymentStatus = pick({
  NOT_REQUIRED: 'Thanh toán khi nhận hàng',
  UNPAID: 'Chưa thanh toán',
  PENDING: 'Đang xử lý thanh toán',
  PAID: 'Đã thanh toán',
  NEEDS_CHECK: 'Đang đối soát',
})
export const paymentMethod = pick({ ONLINE: 'Thanh toán online', COD: 'Thanh toán khi nhận hàng (COD)' })
export const complaintStatus = pick({
  OPEN: 'Đã tiếp nhận',
  NEED_EVIDENCE: 'Cần bổ sung bằng chứng',
  AWAITING_SELLER: 'Chờ cửa hàng giải trình',
  ESCALATED: 'Đã chuyển cấp xử lý',
  RESOLVED: 'Đã giải quyết',
  CLOSED: 'Đã đóng',
})
export const verification = pick({ UNVERIFIED: 'Chưa xác minh', CONFIRMED: 'Khiếu nại đúng', NOT_CONFIRMED: 'Khiếu nại không đúng' })
export const issueType = pick({
  WRONG_DESCRIPTION: 'Sai với mô tả',
  INGREDIENT: 'Thành phần khác với nhãn',
  DAMAGED: 'Hàng hỏng, vỡ',
  NOT_RECEIVED: 'Chưa nhận được hàng',
  OTHER: 'Vấn đề khác',
})
export const refundStatus = pick({
  UNDER_REVIEW: 'Đang xem xét',
  ESCALATED: 'Đã chuyển cấp xử lý',
  APPROVED: 'Đã duyệt',
  REJECTED: 'Từ chối',
  COMPLETED: 'Đã hoàn tiền',
  FAILED: 'Hoàn tiền lỗi, đang xử lý lại',
})
/** The same, as the staff area says it: somebody has to send the money again. */
export const refundState = (code: string) => (code === 'FAILED' ? 'Chuyển tiền lỗi, cần chuyển lại' : refundStatus(code))
/** Who sent a piece of evidence, as the reader sees it: "Bạn" is the one looking at the page. */
export const evidenceBy = pick({ BUYER: 'Bạn', SELLER: 'Cửa hàng', STAFF: 'Nhân viên' })
export const evidenceBySeller = pick({ BUYER: 'Người mua', SELLER: 'Bạn', STAFF: 'Nhân viên' })
export const evidenceByStaff = pick({ BUYER: 'Người mua', SELLER: 'Cửa hàng', STAFF: 'Nhân viên' })
export const complaintOpen = (status: string) => !['RESOLVED', 'CLOSED'].includes(status)

export const sellingStatus = pick({
  PENDING: 'Đang chờ duyệt hồ sơ',
  ACTIVE: 'Đang hoạt động',
  TEMP_SUSPENDED: 'Tạm ngưng bán',
  SUSPENDED: 'Bị đình chỉ',
  REJECTED: 'Hồ sơ bị từ chối',
})
/** The same, as the staff area says it. */
export const shopStatus = pick({ ACTIVE: 'Đang bán', TEMP_SUSPENDED: 'Tạm dừng', SUSPENDED: 'Bị đình chỉ', PENDING: 'Chờ duyệt', NEED_MORE: 'Chờ bổ sung hồ sơ', REJECTED: 'Bị từ chối' })
export const reviewStatus = pick({
  DRAFT: 'Bản nháp',
  PENDING: 'Đang chờ duyệt',
  NEED_MORE: 'Cần bổ sung',
  APPROVED: 'Đã duyệt',
  REJECTED: 'Bị từ chối',
  SUPERSEDED: 'Đã có bản mới hơn',
})
export const applicationStatus = reviewStatus
export const avoidState = pick({ PRESENT: 'Có', MAY_CONTAIN: 'Có thể chứa', ABSENT: 'Không có', UNKNOWN: 'Chưa rõ' })
export const imageFace = pick({ FRONT: 'Mặt trước', INGREDIENTS: 'Bảng thành phần', BARCODE: 'Mã vạch', OTHER: 'Mặt khác' })
export const purchaseBlock = pick({
  SELLER_NOT_ACTIVE: 'Cửa hàng chưa hoạt động',
  CATEGORY_NOT_GRANTED: 'Chưa được cấp quyền bán ngành hàng này',
  SELLER_HIDDEN: 'Bạn đang ẩn sản phẩm',
  STAFF_HIDDEN: 'Sản phẩm bị ẩn bởi nhân viên',
  LATEST_VERSION_NOT_APPROVED: 'Phiên bản mới nhất chưa được duyệt',
  NO_SELLABLE_BATCH: 'Chưa có lô hàng còn hạn và còn hàng',
})
export const measureAction = pick({ HIDE_PRODUCT: 'Ẩn sản phẩm', LOCK_BATCH: 'Khóa lô hàng' })
export const measureStatus = pick({ PROPOSED: 'Đề xuất', ESCALATED: 'Đã chuyển cấp', APPLIED: 'Đang áp dụng', REJECTED: 'Không áp dụng', LIFTED: 'Đã gỡ' })
/** The same, as the staff area says it. */
export const measureState = pick({ PROPOSED: 'Chờ quyết định', ESCALATED: 'Chờ quản trị viên quyết định', APPLIED: 'Đang áp dụng', REJECTED: 'Đã từ chối', LIFTED: 'Đã gỡ' })
/** Role names are data; the three the system starts with are said in Vietnamese. */
export const roleName = pick({ Moderator: 'Kiểm duyệt viên', Support: 'Nhân viên hỗ trợ', Administrator: 'Quản trị viên' })
export const businessType = pick({ HOUSEHOLD: 'Hộ kinh doanh', ENTERPRISE: 'Doanh nghiệp' })
export const checkStatus = pick({ UNCHECKED: 'Chưa kiểm tra', VALID: 'Hợp lệ', INVALID: 'Không hợp lệ', EXPIRED: 'Hết hạn' })
export const decisionType = pick({ APPROVE: 'Đã duyệt', REQUEST_MORE: 'Yêu cầu bổ sung', REJECT: 'Từ chối', AUTO_SUSPEND: 'Tự động tạm ngưng', SUSPEND: 'Đình chỉ', RESTORE: 'Khôi phục' })
/** The same, as the staff area says it (shopStatus). */
export const shopDecision = (code: string) => (code === 'AUTO_SUSPEND' ? 'Tự động tạm dừng' : decisionType(code))
export const scopeStatus = pick({ REQUESTED: 'đang xin', GRANTED: 'đã cấp', REFUSED: 'chưa cấp' })
/** Where a category stands for the shop now. */
export const categoryState = pick({ GRANTED: 'Đang được bán', PENDING: 'Đang chờ duyệt', REFUSED: 'Chưa được cấp', NEED_MORE: 'Cần bổ sung hồ sơ', REJECTED: 'Hồ sơ bị từ chối', NOT_HELD: 'Không còn được bán' })
