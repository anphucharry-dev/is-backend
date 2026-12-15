import { Route, Routes } from 'react-router-dom'
import { RequireBuyer } from './auth/Guards'
import { Layout } from './components/Layout'
import { Home } from './pages/Home'
import { Login } from './pages/Login'
import { Account, ComingNext, NotFound } from './pages/Misc'
import { ProductPage } from './pages/Product'
import { Register } from './pages/Register'
import { Search } from './pages/Search'

export function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Home />} />
        <Route path="tim-kiem" element={<Search />} />
        <Route path="san-pham/:id" element={<ProductPage />} />
        <Route path="dang-nhap" element={<Login />} />
        <Route path="dang-ky" element={<Register />} />
        <Route element={<RequireBuyer />}>
          <Route path="tai-khoan" element={<Account />} />
          <Route path="gio-hang" element={<ComingNext title="Giỏ hàng" />} />
        </Route>
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  )
}
