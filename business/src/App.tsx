import { BrowserRouter, Route, Routes } from "react-router-dom";
import { ErrorNote } from "./components/PageHeader";
import { Shell } from "./components/Shell";
import { AuthProvider, useAuth } from "./lib/auth";
import { BusinessProvider, useBusiness } from "./lib/business";
import Audit from "./pages/Audit";
import AuthScreen from "./pages/AuthScreen";
import Cash from "./pages/Cash";
import CreateBusiness from "./pages/CreateBusiness";
import Debtors from "./pages/Debtors";
import Sell from "./pages/Sell";
import Shield, { ShieldReportPage } from "./pages/Shield";
import Sort from "./pages/Sort";
import Staff from "./pages/Staff";
import Today from "./pages/Today";
import Upload from "./pages/Upload";

function Books() {
  const { list, biz, error, reload } = useBusiness();
  if (error) return <ErrorNote message={error} onRetry={reload} />;
  if (!list) return <div className="glass h-32 animate-pulse" />;
  if (!biz) return <CreateBusiness />;
  if (biz.role === "staff") {
    return (
      <Routes>
        <Route path="/cash" element={<Cash />} />
        <Route path="*" element={<Sell />} />
      </Routes>
    );
  }
  return (
    <Routes>
      <Route path="/" element={<Today />} />
      <Route path="/shield" element={<Shield />} />
      <Route path="/shield/report" element={<ShieldReportPage />} />
      <Route path="/audit" element={<Audit />} />
      <Route path="/cash" element={<Cash />} />
      <Route path="/sell" element={<Sell />} />
      <Route path="/debtors" element={<Debtors />} />
      <Route path="/staff" element={<Staff />} />
      <Route path="/sort" element={<Sort />} />
      <Route path="/upload" element={<Upload />} />
      <Route path="/new" element={<CreateBusiness />} />
      <Route path="*" element={<Today />} />
    </Routes>
  );
}

function Gate() {
  const { user, ready } = useAuth();
  if (!ready) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-midnight">
        <div className="logo-mark h-11 w-11 animate-pulse rounded-2xl" aria-label="Loading" />
      </div>
    );
  }
  if (!user) return <AuthScreen />;
  return (
    <BusinessProvider>
      <Shell>
        <Books />
      </Shell>
    </BusinessProvider>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Gate />
      </AuthProvider>
    </BrowserRouter>
  );
}
