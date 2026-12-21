import { createContext, useContext, useState, useEffect, useCallback } from "react";
import { api } from "../api/client";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(undefined); // undefined = loading
  const [loading, setLoading] = useState(true);

  // Check existing session on mount
  useEffect(() => {
    api
      .get("/auth/me")
      .then((data) => setUser(data.user))
      .catch(() => api.post("/auth/guest").then((data) => setUser(data.user)).catch(() => setUser(null)))
      .finally(() => setLoading(false));
  }, []);

  const register = useCallback(async ({ email, password, name }) => {
    // Sends OTP — does NOT set user
    const data = await api.post("/auth/register", { email, password, name });
    return data;
  }, []);

  const login = useCallback(async ({ email, password }) => {
    const data = await api.post("/auth/login", { email, password });
    setUser(data.user);
    return data;
  }, []);

  const logout = useCallback(async () => {
    await api.post("/auth/logout");
    // Logout clears the cookie; start a fresh guest so ProtectedRoute has a user.
    try {
      const data = await api.post("/auth/guest");
      setUser(data.user);
    } catch {
      setUser(null);
    }
  }, []);

  const upgrade = useCallback(async ({ email, password, name }) => {
    // Sends OTP — does NOT set user yet (upgrade completes after verify)
    const data = await api.post("/auth/upgrade", { email, password, name });
    return data;
  }, []);

  const verifyOTP = useCallback(async ({ email, otp }) => {
    const data = await api.post("/auth/verify-otp", { email, otp });
    setUser(data.user);
    return data;
  }, []);

  const resendOTP = useCallback(async ({ email }) => {
    const data = await api.post("/auth/resend-otp", { email });
    return data;
  }, []);

  const forgotPassword = useCallback(
    ({ email }) => api.post("/auth/forgot-password", { email }),
    [],
  );

  const resetPassword = useCallback(
    ({ token, password, confirmPassword }) =>
      api.post("/auth/reset-password", { token, password, confirm_password: confirmPassword }),
    [],
  );

  const isGuest = user?.role === "guest";

  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        isGuest,
        register,
        login,
        logout,
        upgrade,
        verifyOTP,
        resendOTP,
        forgotPassword,
        resetPassword,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used within AuthProvider");
  return context;
}
