import type { ReactNode } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { homePathFor, useAuth } from "./auth";
import type { Role } from "./types";
import LoginPage from "./pages/LoginPage";
import ChatPage from "./pages/ChatPage";
import AdminPage from "./pages/AdminPage";

function RequireRole({ roles, children }: { roles: Role[]; children: ReactNode }) {
  const { user } = useAuth();
  if (!user) return <Navigate to="/login" replace />;
  if (!roles.includes(user.role)) return <Navigate to={homePathFor(user)} replace />;
  return <>{children}</>;
}

export default function App() {
  const { user } = useAuth();
  return (
    <Routes>
      <Route path="/login" element={user ? <Navigate to={homePathFor(user)} replace /> : <LoginPage />} />
      <Route
        path="/chat"
        element={
          <RequireRole roles={["customer"]}>
            <ChatPage />
          </RequireRole>
        }
      />
      <Route
        path="/admin/*"
        element={
          <RequireRole roles={["admin", "operator"]}>
            <AdminPage />
          </RequireRole>
        }
      />
      <Route path="*" element={<Navigate to={homePathFor(user)} replace />} />
    </Routes>
  );
}
