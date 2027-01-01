import { FormEvent, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { api } from "../api";
import { SignInPage } from "../components/Water";

export default function ResetPassword() {
  const [params] = useSearchParams();
  const token = params.get("token") || "";
  const navigate = useNavigate();
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!token) {
      setError("Missing reset token.");
      return;
    }
    setError("");
    setLoading(true);
    try {
      const res = await api<{ detail: string }>("/auth/reset-password", {
        method: "POST",
        body: JSON.stringify({ token, password }),
      });
      setMessage(res.detail);
      setTimeout(() => navigate("/login"), 2000);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Reset failed");
    } finally {
      setLoading(false);
    }
  };

  if (!token) {
    return (
      <SignInPage>
        <div className="sign-in-card text-center">
          <p className="text-red-300 mb-4">Invalid reset link.</p>
          <Link to="/forgot-password" className="text-sm text-render-muted hover:text-white">
            Request a new link
          </Link>
        </div>
      </SignInPage>
    );
  }

  return (
    <SignInPage>
      <form onSubmit={submit} className="sign-in-card">
        <h1 className="text-xl font-semibold text-render-text mb-6">Set new password</h1>
        {message && (
          <p className="mb-4 rounded-xl border border-water-teal/40 bg-water-teal/15 px-4 py-3 text-sm text-water-mint">
            {message}
          </p>
        )}
        {error && (
          <p className="mb-4 rounded-xl border border-red-900/50 bg-red-950/30 px-4 py-3 text-sm text-red-300">
            {error}
          </p>
        )}
        <input
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          className="input-field mb-6"
          minLength={8}
          required
        />
        <button type="submit" className="btn-primary w-full" disabled={loading}>
          {loading ? "Saving…" : "Update password"}
        </button>
      </form>
    </SignInPage>
  );
}
