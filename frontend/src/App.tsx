import { Navigate, Route, Routes } from 'react-router-dom'
import { RequireBuyer, RequireSeller, RequireStaff } from './auth/Guards'
import { AdminHome, AdminLayout, AdminNotFound, AdminPage } from './admin/AdminLayout'
import { ApplicationDetail, Applications } from './admin/Applications'
import { Audit } from './admin/Audit'
import { StaffComplaintDetail, StaffComplaints } from './admin/Complaints'
import { Criteria } from './admin/Criteria'
import { MeasureDetail } from './admin/MeasureDetail'
import { Measures } from './admin/Measures'
import { Money } from './admin/Money'
import { NewMeasure } from './admin/NewMeasure'
import { Permissions } from './admin/Permissions'
import { SellerRights, Sellers } from './admin/Sellers'
import { VersionDetail, Versions } from './admin/Versions'
import { Layout } from './components/Layout'
import { Addresses } from './pages/Addresses'
import { BlogDetail } from './pages/BlogDetail'
import { BlogList } from './pages/BlogList'
import { Cart } from './pages/Cart'
import { Checkout } from './pages/Checkout'
import { ComplaintDetail, Complaints, NewComplaint, Refunds } from './pages/Complaints'
import { Home } from './pages/Home'
import { Login } from './pages/Login'
import { Account, NotFound } from './pages/Misc'
import { OrderDetail } from './pages/OrderDetail'
import { Orders } from './pages/Orders'
import { Pay } from './pages/Pay'
import { PhotoCredits } from './pages/PhotoCredits'
import { ProductPage } from './pages/Product'
import { Register } from './pages/Register'
import { Search } from './pages/Search'
import { Channel } from './seller/Channel'
import { ShopComplaints, ShopMeasures } from './seller/Complaints'
import { Dashboard } from './seller/Dashboard'
import { ShopFinance } from './seller/Finance'
import { ShopOrders } from './seller/Orders'
import { ProductEdit } from './seller/ProductEdit'
import { NewProduct, ShopProducts } from './seller/Products'
import { ShopReviews } from './seller/Reviews'
import { SellerRegister } from './seller/Register'
import { SellerLayout } from './seller/SellerLayout'

export function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Home />} />
        <Route path="tim-kiem" element={<Search />} />
        <Route path="san-pham/:id" element={<ProductPage />} />
        <Route path="blog" element={<BlogList />} />
        <Route path="blog/:slug" element={<BlogDetail />} />
        <Route path="nguon-anh" element={<PhotoCredits />} />
        <Route path="dang-nhap" element={<Login />} />
        <Route path="dang-ky" element={<Register />} />
        <Route element={<RequireBuyer />}>
          <Route path="tai-khoan" element={<Account />} />
          <Route path="tai-khoan/dia-chi" element={<Addresses />} />
          <Route path="gio-hang" element={<Cart />} />
          <Route path="thanh-toan" element={<Checkout />} />
          <Route path="thanh-toan/:orderId" element={<Pay />} />
          <Route path="don-hang" element={<Orders />} />
          <Route path="don-hang/:id" element={<OrderDetail />} />
          <Route path="khieu-nai" element={<Complaints />} />
          <Route path="khieu-nai/moi" element={<NewComplaint />} />
          <Route path="khieu-nai/:id" element={<ComplaintDetail />} />
          <Route path="hoan-tien" element={<Refunds />} />
        </Route>
        <Route path="kenh-nguoi-ban" element={<Channel />} />
        <Route path="seller" element={<Navigate to="/ban-hang" replace />} />
        <Route path="seller/*" element={<Navigate to="/ban-hang" replace />} />
        <Route path="ban-hang/dang-ky" element={<SellerRegister />} />
        <Route path="ban-hang" element={<RequireSeller />}>
          <Route element={<SellerLayout />}>
            <Route index element={<Dashboard />} />
            <Route path="san-pham" element={<ShopProducts />} />
            <Route path="san-pham/moi" element={<NewProduct />} />
            <Route path="san-pham/:id" element={<ProductEdit />} />
            <Route path="don-hang" element={<ShopOrders />} />
            <Route path="khieu-nai" element={<ShopComplaints />} />
            <Route path="danh-gia" element={<ShopReviews />} />
            <Route path="bao-cao" element={<ShopFinance />} />
            <Route path="bien-phap" element={<ShopMeasures />} />
          </Route>
        </Route>
        <Route path="admin" element={<RequireStaff />}>
          <Route element={<AdminLayout />}>
            <Route index element={<AdminHome />} />
            <Route element={<AdminPage path="/admin/ho-so-nguoi-ban" />}>
              <Route path="ho-so-nguoi-ban" element={<Applications />} />
              <Route path="ho-so-nguoi-ban/:id" element={<ApplicationDetail />} />
            </Route>
            <Route element={<AdminPage path="/admin/phien-ban-san-pham" />}>
              <Route path="phien-ban-san-pham" element={<Versions />} />
              <Route path="phien-ban-san-pham/:id" element={<VersionDetail />} />
            </Route>
            <Route element={<AdminPage path="/admin/khieu-nai" />}>
              <Route path="khieu-nai" element={<StaffComplaints />} />
              <Route path="khieu-nai/:id" element={<StaffComplaintDetail />} />
            </Route>
            <Route element={<AdminPage path="/admin/san-pham-vi-pham" />}>
              <Route path="san-pham-vi-pham" element={<Measures />} />
              <Route path="san-pham-vi-pham/moi" element={<NewMeasure />} />
              <Route path="san-pham-vi-pham/:id" element={<MeasureDetail />} />
            </Route>
            <Route element={<AdminPage path="/admin/hoan-tien" />}><Route path="hoan-tien" element={<Money />} /></Route>
            <Route element={<AdminPage path="/admin/phan-quyen" />}><Route path="phan-quyen" element={<Permissions />} /></Route>
            <Route element={<AdminPage path="/admin/tieu-chi" />}><Route path="tieu-chi" element={<Criteria />} /></Route>
            <Route element={<AdminPage path="/admin/nhat-ky" />}><Route path="nhat-ky" element={<Audit />} /></Route>
            <Route element={<AdminPage path="/admin/nguoi-ban" />}>
              <Route path="nguoi-ban" element={<Sellers />} />
              <Route path="nguoi-ban/:id" element={<SellerRights />} />
            </Route>
            <Route path="*" element={<AdminNotFound />} />
          </Route>
        </Route>
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  )
}
