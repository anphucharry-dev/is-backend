/** Reasons people pick with one click; each can be edited afterwards. Long enough for the box they are meant for. */
import type { StaffAction } from './complaintView'

type Decision = 'APPROVE' | 'REQUEST_MORE' | 'REJECT'
export const APPLICATION_REASONS: Record<Decision, string[]> = {
  APPROVE: ['Hồ sơ đầy đủ, giấy tờ hợp lệ', 'Thông tin khớp với giấy tờ đã nộp', 'Đã bổ sung đủ theo yêu cầu'],
  REQUEST_MORE: ['Ảnh chụp giấy tờ bị mờ, vui lòng chụp lại', 'Tên trên giấy tờ khác tên trong hồ sơ', 'Giấy tờ đã hết hạn, vui lòng nộp giấy còn hạn', 'Thiếu giấy tờ bắt buộc'],
  REJECT: ['Thông tin trong hồ sơ không đúng sự thật', 'Giấy tờ không hợp lệ', 'Ngành nghề kinh doanh không phù hợp với sàn'],
}
export const VERSION_REASONS: Record<Decision, string[]> = {
  APPROVE: ['Khai báo khớp với nhãn', 'Giấy tờ đầy đủ, hợp lệ', 'Đã sửa đúng theo yêu cầu'],
  REQUEST_MORE: ['Ảnh nhãn bị mờ, vui lòng chụp lại', 'Thành phần khai báo khác với nhãn', 'Thiếu giấy tờ của sản phẩm', 'Chưa khai đủ nguyên liệu cần tránh'],
  REJECT: ['Sản phẩm có nguyên liệu không chay', 'Thông tin sản phẩm không đúng sự thật', 'Sản phẩm không thuộc nhóm hàng được bán'],
}
export const CASE_REASONS: Record<StaffAction, string[]> = {
  'resolve-yes': ['Bằng chứng cho thấy hàng bị lỗi', 'Hàng giao không đúng với mô tả', 'Cửa hàng đã xác nhận lỗi của mình'],
  'resolve-no': ['Bằng chứng không cho thấy lỗi của hàng', 'Hàng giao đúng với mô tả', 'Lỗi xảy ra sau khi đã nhận hàng'],
  'request-evidence': ['Vui lòng gửi ảnh rõ của sản phẩm', 'Vui lòng gửi ảnh nhãn và hạn dùng', 'Vui lòng gửi ảnh gói hàng khi nhận'],
  'ask-seller': ['Vui lòng giải thích về lỗi người mua nêu', 'Vui lòng gửi ảnh hàng trước khi giao', 'Vui lòng cho biết cách xử lý của cửa hàng'],
  resume: ['Đã có đủ thông tin', 'Đã chờ đủ lâu', 'Không cần thêm bằng chứng'],
  close: ['Người mua và cửa hàng đã tự thỏa thuận', 'Người mua không gửi bằng chứng', 'Khiếu nại bị gửi trùng'],
}
export const SUSPEND_REASONS = ['Bán hàng không đúng với giấy tờ đã nộp', 'Nhiều khiếu nại đúng về chất lượng hàng', 'Thông tin cửa hàng không đúng sự thật', 'Cửa hàng yêu cầu ngừng bán']
export const RESTORE_REASONS = ['Đã nộp đủ giấy tờ còn hạn', 'Cửa hàng đã khắc phục vi phạm', 'Đã kiểm tra lại, cửa hàng không vi phạm']
export const MEASURE_REASONS = ['Hàng bị hỏng hoặc có mùi lạ', 'Nhãn không đúng với sản phẩm', 'Có thành phần không chay hoặc gây dị ứng', 'Có dấu hiệu ảnh hưởng sức khỏe']
export const REJECT_MEASURE_REASONS = ['Chưa đủ căn cứ', 'Lỗi chỉ xảy ra ở một đơn hàng', 'Chỉ cần khóa lô hàng bị lỗi']
export const NO_MEASURE_REASONS = ['Lỗi chỉ xảy ra ở một đơn hàng', 'Lỗi do giao hàng, không do sản phẩm', 'Cửa hàng đã khắc phục lỗi']
export const LIFT_REASONS = ['Đã kiểm tra lại, hàng đạt yêu cầu', 'Cửa hàng đã khắc phục lỗi', 'Biện pháp được áp dụng nhầm']
export const REFUND_REASONS = ['Hàng bị lỗi hoặc hỏng', 'Hàng giao không đúng với mô tả', 'Người mua không nhận được hàng']
export const REFUSE_REFUND_REASONS = ['Chưa đủ căn cứ để hoàn tiền', 'Số tiền đề xuất không đúng', 'Khoản hoàn bị đề xuất trùng']
export const CONFIRM_PAYMENT_REASONS = ['Đã thấy tiền trên sao kê của cổng thanh toán', 'Cổng thanh toán xác nhận giao dịch thành công']
export const FAIL_PAYMENT_REASONS = ['Không thấy tiền trên sao kê của cổng thanh toán', 'Cổng thanh toán xác nhận giao dịch không thành công']
export const ROLE_REASONS = ['Phân công công việc thay đổi', 'Nhân viên chuyển bộ phận', 'Sửa lại quyền đã cấp nhầm']
export const CRITERIA_REASONS = ['Theo quy định mới của pháp luật', 'Theo quyết định của ban quản lý sàn', 'Sửa lại thông tin nhập nhầm']
export const PAPER_REASONS = ['Tên trên giấy khác tên trong hồ sơ', 'Ảnh mờ, không đọc được', 'Không tra được số giấy ở nơi cấp', 'Giấy bị sửa hoặc thiếu trang']
