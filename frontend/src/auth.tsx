import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api, type Me } from "./api";

interface Ctx { me: Me | null; loading: boolean; login: (email: string, pw: string) => Promise<Me>; logout: () => void; refresh: () => Promise<void> }
const AuthCtx = createContext<Ctx>(null as unknown as Ctx);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null>(null);
  const [loading, setLoading] = useState(true);

  const refresh = useCallback(async () => {
    if (!sessionStorage.getItem("cg_token")) { setMe(null); setLoading(false); return; }
    try { setMe((await api.get<Me>("/api/auth/me")).data); } catch { setMe(null); } finally { setLoading(false); }
  }, []);

  useEffect(() => { refresh(); }, [refresh]);

  const login = async (email: string, pw: string) => {
    const body = new URLSearchParams({ username: email, password: pw });
    const r = await api.post("/api/auth/login", body);
    sessionStorage.setItem("cg_token", r.data.access_token);
    const m = (await api.get<Me>("/api/auth/me")).data;
    setMe(m);
    return m;
  };
  const logout = () => { sessionStorage.clear(); setMe(null); };
  return <AuthCtx.Provider value={{ me, loading, login, logout, refresh }}>{children}</AuthCtx.Provider>;
}

export const useAuth = () => useContext(AuthCtx);
export const homeFor = (role?: string) => (role === "admin" ? "/admin" : role === "officer" ? "/officer" : "/citizen");
