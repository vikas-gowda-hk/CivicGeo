import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider, homeFor, useAuth } from "./auth";
import ComplaintDetailView from "./components/ComplaintDetail";
import Layout from "./components/Layout";
import { Spinner } from "./components/ui";
import "./index.css";
import { AdminAI, AdminAudit, AdminComplaints, AdminDepartments, AdminMap, AdminOverview, AdminUsers } from "./pages/admin/Admin";
import { CitizenDashboard, SubmitComplaint } from "./pages/citizen/Citizen";
import { OfficerDashboard, OfficerMap } from "./pages/officer/Officer";
import { Landing, Login, Profile, Register } from "./pages/Public";

function Guard({ roles, children }: { roles?: string[]; children: React.ReactNode }) {
  const { me, loading } = useAuth();
  if (loading) return <Spinner />;
  if (!me) return <Navigate to="/login" replace />;
  if (roles && !roles.includes(me.role)) return <Navigate to={homeFor(me.role)} replace />;
  return <Layout>{children}</Layout>;
}

function App() {
  return (
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route path="/login" element={<Login />} />
      <Route path="/register" element={<Register />} />
      <Route path="/profile" element={<Guard><Profile /></Guard>} />
      <Route path="/citizen" element={<Guard roles={["citizen"]}><CitizenDashboard /></Guard>} />
      <Route path="/citizen/new" element={<Guard roles={["citizen"]}><SubmitComplaint /></Guard>} />
      <Route path="/citizen/complaints/:id" element={<Guard roles={["citizen"]}><ComplaintDetailView base="/citizen/complaints" /></Guard>} />
      <Route path="/officer" element={<Guard roles={["officer"]}><OfficerDashboard /></Guard>} />
      <Route path="/officer/map" element={<Guard roles={["officer"]}><OfficerMap /></Guard>} />
      <Route path="/officer/complaints/:id" element={<Guard roles={["officer"]}><ComplaintDetailView base="/officer/complaints" /></Guard>} />
      <Route path="/admin" element={<Guard roles={["admin"]}><AdminOverview /></Guard>} />
      <Route path="/admin/review" element={<Guard roles={["admin"]}><AdminComplaints review /></Guard>} />
      <Route path="/admin/complaints" element={<Guard roles={["admin"]}><AdminComplaints /></Guard>} />
      <Route path="/admin/complaints/:id" element={<Guard roles={["admin"]}><ComplaintDetailView base="/admin/complaints" /></Guard>} />
      <Route path="/admin/map" element={<Guard roles={["admin"]}><AdminMap /></Guard>} />
      <Route path="/admin/departments" element={<Guard roles={["admin"]}><AdminDepartments /></Guard>} />
      <Route path="/admin/users" element={<Guard roles={["admin"]}><AdminUsers /></Guard>} />
      <Route path="/admin/ai" element={<Guard roles={["admin"]}><AdminAI /></Guard>} />
      <Route path="/admin/audit" element={<Guard roles={["admin"]}><AdminAudit /></Guard>} />
      <Route path="*" element={<Navigate to="/" />} />
    </Routes>
  );
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode><BrowserRouter><AuthProvider><App /></AuthProvider></BrowserRouter></React.StrictMode>,
);
