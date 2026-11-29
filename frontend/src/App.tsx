import { BrowserRouter, Route, Routes } from "react-router-dom";
import Dashboard from "./pages/Dashboard";
import Home from "./pages/Home";
import Login from "./pages/Login";
import { FavoritesPage, OffersPage } from "./pages/MemberPages";
import OfferDetail from "./pages/OfferDetail";
import Profile from "./pages/Profile";
import Register from "./pages/Register";

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Register />} />
        <Route path="/accueil" element={<Dashboard />} />
        <Route path="/offres" element={<OffersPage />} />
        <Route path="/offres/detail" element={<OfferDetail />} />
        <Route path="/favoris" element={<FavoritesPage />} />
        <Route path="/profil" element={<Profile />} />
      </Routes>
    </BrowserRouter>
  );
}
