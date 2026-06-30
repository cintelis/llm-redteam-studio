import { Routes, Route } from "react-router-dom";
import Layout from "./components/Layout.tsx";
import Dashboard from "./pages/Dashboard.tsx";
import Targets from "./pages/Targets.tsx";
import NewScan from "./pages/NewScan.tsx";
import Runs from "./pages/Runs.tsx";
import RunDetail from "./pages/RunDetail.tsx";
import Compare from "./pages/Compare.tsx";
import Findings from "./pages/Findings.tsx";

export default function App() {
  return (
    <Layout>
      <Routes>
        <Route path="/" element={<Dashboard />} />
        <Route path="/scan" element={<NewScan />} />
        <Route path="/targets" element={<Targets />} />
        <Route path="/runs" element={<Runs />} />
        <Route path="/runs/:id" element={<RunDetail />} />
        <Route path="/compare" element={<Compare />} />
        <Route path="/findings" element={<Findings />} />
      </Routes>
    </Layout>
  );
}
