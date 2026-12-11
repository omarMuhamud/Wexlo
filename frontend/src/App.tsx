import { BrowserRouter, Route, Routes } from "react-router-dom";
import { Shell } from "./components/Shell";
import Budgets from "./pages/Budgets";
import Dashboard from "./pages/Dashboard";
import Goals from "./pages/Goals";
import Reports from "./pages/Reports";
import Transactions from "./pages/Transactions";

export default function App() {
  return (
    <BrowserRouter>
      <Shell>
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/transactions" element={<Transactions />} />
          <Route path="/budgets" element={<Budgets />} />
          <Route path="/reports" element={<Reports />} />
          <Route path="/goals" element={<Goals />} />
          <Route path="*" element={<Dashboard />} />
        </Routes>
      </Shell>
    </BrowserRouter>
  );
}
