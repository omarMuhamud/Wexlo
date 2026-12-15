import { BrowserRouter, Route, Routes } from "react-router-dom";
import { Shell } from "./components/Shell";
import { AuthProvider, useAuth } from "./lib/auth";
import Ask from "./pages/Ask";
import AuthScreen from "./pages/AuthScreen";
import Budgets from "./pages/Budgets";
import Business from "./pages/Business";
import Dashboard from "./pages/Dashboard";
import Goals from "./pages/Goals";
import Reports from "./pages/Reports";
import Transactions from "./pages/Transactions";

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
    <Shell>
      <Routes>
        <Route path="/" element={<Dashboard />} />
        <Route path="/transactions" element={<Transactions />} />
        <Route path="/budgets" element={<Budgets />} />
        <Route path="/reports" element={<Reports />} />
        <Route path="/goals" element={<Goals />} />
        <Route path="/ask" element={<Ask />} />
        <Route path="/business" element={<Business />} />
        <Route path="*" element={<Dashboard />} />
      </Routes>
    </Shell>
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
