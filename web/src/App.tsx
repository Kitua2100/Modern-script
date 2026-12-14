import { FormEvent, useCallback, useEffect, useState } from "react";
import { Administrator, AuditEvent, Host, Plan, api, post } from "./api";

type Session = { administrator: Administrator; mfa_enabled?: boolean };
type AdminRecord = Administrator & { disabled: boolean; mfa_enabled: boolean };

export default function App() {
  const [session, setSession] = useState<Session | null>(null);
  const [checking, setChecking] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [otp, setOtp] = useState("");
  const [recoveryCode, setRecoveryCode] = useState("");
  const [recoveryCodes, setRecoveryCodes] = useState<string[]>([]);
  const [recoveryPassword, setRecoveryPassword] = useState("");
  const [recoveryOTP, setRecoveryOTP] = useState("");
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [passwordOTP, setPasswordOTP] = useState("");
  const [host, setHost] = useState<Host | null>(null);
  const [admins, setAdmins] = useState<AdminRecord[]>([]);
  const [audit, setAudit] = useState<AuditEvent[]>([]);
  const [path, setPath] = useState("managed/example.conf");
  const [content, setContent] = useState("");
  const [plan, setPlan] = useState<Plan | null>(null);
  const [operationId, setOperationId] = useState("");
  const [mfaSecret, setMfaSecret] = useState("");
  const [mfaCode, setMfaCode] = useState("");
  const [mfaPassword, setMfaPassword] = useState("");
  const [mfaDisablePassword, setMfaDisablePassword] = useState("");
  const [mfaDisableCode, setMfaDisableCode] = useState("");
  const [newAdmin, setNewAdmin] = useState({ username: "", password: "", role: "viewer" });

  const refresh = useCallback(async () => {
    const me = await api<Session>("/api/v1/auth/me");
    setSession(me);
    if (!me.mfa_enabled) { setHost(null); setAdmins([]); setAudit([]); return; }
    const h = await api<Host>("/api/v1/host");
    setHost(h);
    if (me.administrator.role === "administrator") {
      const [a, e] = await Promise.all([
        api<{ administrators: AdminRecord[] }>("/api/v1/admins"),
        api<{ events: AuditEvent[] }>("/api/v1/audit?limit=50")
      ]);
      setAdmins(a.administrators);
      setAudit(e.events);
    }
  }, []);

  useEffect(() => {
    refresh().catch(() => setSession(null)).finally(() => setChecking(false));
  }, [refresh]);

  async function login(event: FormEvent) {
    event.preventDefault(); setError(""); setNotice("");
    try {
      await post("/api/v1/auth/login", { username, password, otp, recovery_code: recoveryCode });
      await refresh(); setPassword(""); setOtp(""); setRecoveryCode("");
    } catch (e) { setError((e as Error).message); }
  }
  async function logoutAll() { try { await post("/api/v1/auth/logout-all", {}); } finally { setSession(null); setHost(null); setAdmins([]); setAudit([]); } }
  async function changePassword(event: FormEvent) {
    event.preventDefault(); setError("");
    try { await post("/api/v1/auth/password", { current_password: currentPassword, new_password: newPassword, otp: passwordOTP }); setSession(null); setCurrentPassword(""); setNewPassword(""); setPasswordOTP(""); setNotice("Password changed. Sign in again with your new password."); }
    catch (e) { setError((e as Error).message); }
  }
  async function generateRecoveryCodes() {
    try { const result = await post<{ codes: string[]; warning: string }>("/api/v1/security/mfa/recovery-codes", { password: recoveryPassword, otp: recoveryOTP }); setRecoveryCodes(result.codes); setRecoveryPassword(""); setRecoveryOTP(""); setNotice(result.warning); }
    catch (e) { setError((e as Error).message); }
  }
  async function logout() {
    try { await post("/api/v1/auth/logout", {}); } finally { setSession(null); setHost(null); setAdmins([]); setAudit([]); }
  }
  async function createPlan(event: FormEvent) {
    event.preventDefault(); setError(""); setNotice(""); setPlan(null);
    try { setPlan(await post<Plan>("/api/v1/operations/plan", { path, content })); }
    catch (e) { setError((e as Error).message); }
  }
  async function applyPlan() {
    if (!plan || !window.confirm(`Apply replacement to ${plan.path}? Review the hashes and confirm.`)) return;
    try {
      const result = await post<{ operation_id: string; status: string }>("/api/v1/operations/apply", { path, content, confirm: true, expected_path: plan.path, expected_current_sha256: plan.current_sha256, expected_proposed_sha256: plan.proposed_sha256 });
      setOperationId(result.operation_id); setNotice(`Applied. Operation ID: ${result.operation_id}`); setPlan(null);
    } catch (e) { setError((e as Error).message); }
  }
  async function rollback() {
    if (!operationId || !window.confirm("Roll back this operation? The target must still match the applied content.")) return;
    try { await post(`/api/v1/operations/${encodeURIComponent(operationId)}/rollback`, {}); setNotice("Rollback completed."); setOperationId(""); }
    catch (e) { setError((e as Error).message); }
  }
  async function startMFA() {
    try { const result = await post<{ secret: string; otpauth_url: string }>("/api/v1/security/mfa/setup", { password: mfaPassword }); setMfaSecret(result.secret); setNotice("Add this secret to your authenticator app, then enter its current six-digit code."); }
    catch (e) { setError((e as Error).message); }
  }
  async function disableMFA() {
    try { await post("/api/v1/security/mfa/disable", { password: mfaDisablePassword, code: mfaDisableCode }); setMfaDisablePassword(""); setMfaDisableCode(""); await refresh(); setNotice("MFA disabled. Management functions are locked until MFA is enabled again."); }
    catch (e) { setError((e as Error).message); }
  }
  async function confirmMFA() {
    try { await post("/api/v1/security/mfa/confirm", { code: mfaCode }); setMfaSecret(""); setMfaCode(""); setMfaPassword(""); await refresh(); setNotice("Multi-factor authentication enabled."); }
    catch (e) { setError((e as Error).message); }
  }
  async function addAdmin(event: FormEvent) {
    event.preventDefault();
    try { await post("/api/v1/admins", newAdmin); setNewAdmin({ username: "", password: "", role: "viewer" }); await refresh(); setNotice("Administrator account created."); }
    catch (e) { setError((e as Error).message); }
  }
  async function changeRole(id: number, role: string) {
    try { await api(`/api/v1/admins/${id}`, { method: "PATCH", body: JSON.stringify({ role }) }); await refresh(); }
    catch (e) { setError((e as Error).message); }
  }

  if (checking) return <main className="center"><div className="loader">Loading Modern Script…</div></main>;
  if (!session) return <main className="login-shell">
    <section className="login-card">
      <div className="brand-mark">MS</div><p className="eyebrow">VPS MANAGEMENT PLATFORM</p>
      <h1>Modern Script</h1><p className="muted">Sign in to your administrator console.</p>
      {error && <div className="alert error">{error}</div>}
      <form onSubmit={login} className="stack">
        <label>Username<input autoComplete="username" value={username} onChange={e => setUsername(e.target.value)} required /></label>
        <label>Password<input type="password" autoComplete="current-password" value={password} onChange={e => setPassword(e.target.value)} required /></label>
        <label>Authenticator code <span className="muted">(if enabled)</span><input inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={otp} onChange={e => setOtp(e.target.value.replace(/\D/g, ""))} /></label>
        <label>One-time recovery code <span className="muted">(use instead of authenticator code)</span><input autoComplete="one-time-code" value={recoveryCode} onChange={e => setRecoveryCode(e.target.value.toUpperCase())} /></label>
        <button className="primary">Sign in securely</button>
      </form>
      {notice && <div className="alert success">{notice}</div>}<p className="fine">Sessions are protected by HttpOnly cookies. Never share your password, authenticator code or recovery codes.</p>
    </section>
  </main>;

  const isAdmin = session.administrator.role === "administrator";
  return <div className="app-shell">
    <aside className="sidebar">
      <div className="brand"><span className="brand-mark small">MS</span><div><strong>Modern Script</strong><small>CONTROL PLANE</small></div></div>
      <nav><a href="#overview" className="active">Overview</a><a href="#operations">Operations</a><a href="#security">Security</a>{isAdmin && session.mfa_enabled && <><a href="#administrators">Administrators</a><a href="#audit">Audit trail</a></>}</nav>
      <div className="side-foot"><span className="online-dot" /> Local management API</div>
    </aside>
    <main className="main">
      <header className="topbar"><div><p className="eyebrow">MANAGEMENT CONSOLE</p><h1>Overview</h1></div><div className="account"><span><b>{session.administrator.username}</b><small>{session.administrator.role}</small></span><button className="secondary" onClick={logout}>Sign out</button><button className="secondary" onClick={logoutAll}>Sign out all devices</button></div></header>
      {error && <div className="alert error">{error}<button onClick={() => setError("")}>Dismiss</button></div>}
      {notice && <div className="alert success">{notice}<button onClick={() => setNotice("")}>Dismiss</button></div>}
      <section id="overview" className="metrics">
        <article className="metric"><span>HOST DISTRIBUTION</span><strong>{host?.id || "Unknown"}</strong><small>{host?.pretty_name || "Host detection unavailable"}</small></article>
        <article className="metric"><span>ARCHITECTURE</span><strong>{host?.architecture || "—"}</strong><small>Detected by the Go host adapter</small></article>
        <article className="metric"><span>PLATFORM SUPPORT</span><strong className={host?.supported ? "good" : "warn"}>{host?.supported ? "Supported OS" : "Review required"}</strong><small>Ubuntu and Debian are recognized</small></article>
        <article className="metric"><span>YOUR ACCESS</span><strong>{session.administrator.role}</strong><small>{session.mfa_enabled ? "MFA enabled" : "MFA not enabled"}</small></article>
      </section>
      <section id="operations" className="panel">
        <div className="section-head"><div><p className="eyebrow">TYPED OPERATIONS</p><h2>Managed file change</h2></div><span className="pill">Dry-run first</span></div>
        <p className="muted">The API can only replace files inside the dedicated managed root configured by the server. It does not provide shell access.</p>
        <form onSubmit={createPlan} className="stack">
          <label>Relative path<input value={path} onChange={e => setPath(e.target.value)} required /></label>
          <label>Replacement content<textarea rows={6} value={content} onChange={e => setContent(e.target.value)} placeholder="Paste the complete file content…" required /></label>
          <div className="actions"><button className="primary">Generate dry-run plan</button></div>
        </form>
        {plan && <div className="plan">
          <h3>Review proposed change</h3><dl><dt>Target</dt><dd>{plan.path}</dd><dt>Existing file</dt><dd>{plan.exists ? "Yes" : "No"}</dd><dt>Current SHA-256</dt><dd className="hash">{plan.current_sha256}</dd><dt>Proposed SHA-256</dt><dd className="hash">{plan.proposed_sha256}</dd><dt>New size</dt><dd>{plan.bytes.toLocaleString()} bytes</dd></dl>
          <div className="actions">{(session.administrator.role === "administrator" || session.administrator.role === "operator") && <button className="primary" onClick={applyPlan}>Confirm and apply</button>}<button className="secondary" onClick={() => setPlan(null)}>Cancel</button></div>
        </div>}
        {operationId && <div className="rollback"><div><b>Last operation</b><small className="hash">{operationId}</small></div>{(session.administrator.role === "administrator" || session.administrator.role === "operator") && <button className="danger" onClick={rollback}>Rollback</button>}</div>}
      </section>
      <section id="security" className="panel">
        <div className="section-head"><div><p className="eyebrow">ACCOUNT PROTECTION</p><h2>Multi-factor authentication</h2></div><span className={session.mfa_enabled ? "pill good-bg" : "pill warn-bg"}>{session.mfa_enabled ? "Enabled" : "Recommended"}</span></div>
        {session.mfa_enabled ? <><p className="muted">Authenticator verification is required at sign-in. Keep recovery codes offline. Disabling MFA will lock management functions until you enroll again.</p><div className="stack"><label>Confirm password to issue new recovery codes<input type="password" value={recoveryPassword} onChange={e => setRecoveryPassword(e.target.value)} /></label><label>Current authenticator code<input inputMode="numeric" maxLength={6} value={recoveryOTP} onChange={e => setRecoveryOTP(e.target.value.replace(/\D/g, ""))} /></label><button className="secondary" onClick={generateRecoveryCodes}>Generate new recovery codes</button>{recoveryCodes.length>0 && <div className="secret-box"><small>Save these codes offline. They are displayed only once; generating new codes invalidates old ones.</small>{recoveryCodes.map(code => <code key={code}>{code}</code>)}</div>}<div className="divider" /><label>Current password<input type="password" value={mfaDisablePassword} onChange={e => setMfaDisablePassword(e.target.value)} /></label><label>Current authenticator code<input inputMode="numeric" maxLength={6} value={mfaDisableCode} onChange={e => setMfaDisableCode(e.target.value.replace(/\\D/g, ""))} /></label><button className="danger" onClick={disableMFA}>Disable MFA</button></div></> :
          <><p className="muted">Enable time-based one-time passwords (TOTP) with an authenticator app. Your secret is encrypted at rest on the server.</p>
          <div className="stack"><label>Confirm your password<input type="password" value={mfaPassword} onChange={e => setMfaPassword(e.target.value)} /></label><button className="secondary" onClick={startMFA}>Generate authenticator secret</button>
          {mfaSecret && <><div className="secret-box"><small>Enter this key manually in your authenticator app</small><code>{mfaSecret}</code></div><label>Six-digit code<input inputMode="numeric" maxLength={6} value={mfaCode} onChange={e => setMfaCode(e.target.value.replace(/\D/g, ""))} /></label><button className="primary" onClick={confirmMFA}>Verify and enable MFA</button></>}</div></>}
      </section>
      <section className="panel"><div className="section-head"><div><p className="eyebrow">CREDENTIAL HYGIENE</p><h2>Change password</h2></div></div><form onSubmit={changePassword} className="stack"><label>Current password<input type="password" autoComplete="current-password" value={currentPassword} onChange={e => setCurrentPassword(e.target.value)} required /></label><label>New password (minimum 14 characters)<input type="password" autoComplete="new-password" minLength={14} value={newPassword} onChange={e => setNewPassword(e.target.value)} required /></label>{session.mfa_enabled && <label>Current authenticator code<input inputMode="numeric" maxLength={6} value={passwordOTP} onChange={e => setPasswordOTP(e.target.value.replace(/\D/g, ""))} required /></label>}<button className="primary">Change password and revoke sessions</button></form></section>
      {isAdmin && session.mfa_enabled && <>
        <section id="administrators" className="panel">
          <div className="section-head"><div><p className="eyebrow">ACCESS CONTROL</p><h2>Administrator accounts</h2></div></div>
          <div className="table-wrap"><table><thead><tr><th>Account</th><th>Role</th><th>MFA</th><th>Status</th></tr></thead><tbody>{admins.map(a => <tr key={a.id}><td>{a.username}</td><td><select value={a.role} onChange={e => changeRole(a.id,e.target.value)} disabled={a.id===session.administrator.id}><option value="administrator">Administrator</option><option value="operator">Operator</option><option value="viewer">Viewer</option></select></td><td>{a.mfa_enabled ? "Enabled" : "Not enabled"}</td><td><button className={a.disabled ? "secondary" : "danger"} disabled={a.id===session.administrator.id} onClick={async () => { try { await api(`/api/v1/admins/${a.id}`, { method: "PATCH", body: JSON.stringify({ disabled: !a.disabled }) }); await refresh(); } catch (e) { setError((e as Error).message); } }}>{a.disabled ? "Enable" : "Disable"}</button></td></tr>)}</tbody></table></div>
          <h3>Create account</h3><form onSubmit={addAdmin} className="admin-form"><label>Username<input value={newAdmin.username} onChange={e => setNewAdmin({...newAdmin,username:e.target.value})} required minLength={3} /></label><label>Initial password<input type="password" value={newAdmin.password} onChange={e => setNewAdmin({...newAdmin,password:e.target.value})} required minLength={14} /></label><label>Role<select value={newAdmin.role} onChange={e => setNewAdmin({...newAdmin,role:e.target.value})}><option value="viewer">Viewer</option><option value="operator">Operator</option><option value="administrator">Administrator</option></select></label><button className="primary">Create administrator</button></form>
        </section>
        <section id="audit" className="panel">
          <div className="section-head"><div><p className="eyebrow">ACCOUNTABILITY</p><h2>Recent audit events</h2></div></div>
          <div className="table-wrap"><table><thead><tr><th>Time (UTC)</th><th>Event</th><th>Target</th><th>Outcome</th></tr></thead><tbody>{audit.map(e => <tr key={e.id}><td>{e.created_at}</td><td>{e.event_type}</td><td>{e.target}</td><td>{e.outcome}</td></tr>)}</tbody></table></div>
        </section>
      </>}
      <footer>Modern Script pre-release · Changes require explicit confirmation · No arbitrary shell execution</footer>
    </main>
  </div>;
}
