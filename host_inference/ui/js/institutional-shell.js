/* ============================================================================
   ARCHIPELAGO INSTITUTIONAL SHELL — Shared Role-Aware Workspace Switcher
   Populates [data-inst-shell] with the 5 institutional workspace tiers:
   Public · Student · Faculty · Librarian · Admin.
   Reads /api/auth/me once to show role badge & subtle lock state on elevated hubs.
   ============================================================================ */

(function () {
  const WORKSPACES = [
    { key: 'public', label: 'Public', href: '/', roles: null },
    { key: 'student', label: 'Student', href: '/workspace/student', roles: null },
    { key: 'research', label: 'Research', href: '/research', roles: ['faculty', 'librarian', 'administrator'] },
    { key: 'faculty', label: 'Faculty', href: '/workspace/faculty', roles: ['faculty', 'librarian', 'administrator'] },
    { key: 'librarian', label: 'Librarian', href: '/librarian', roles: ['librarian', 'administrator'] },
    { key: 'admin', label: 'Admin', href: '/workspace/admin', roles: ['librarian', 'administrator'] },
  ];

  async function mountShell() {
    const hosts = document.querySelectorAll('[data-inst-shell]');
    if (!hosts.length) return;

    let principal = null;
    try {
      const cached = sessionStorage.getItem('archipelago_me_cache_v1');
      if (cached) {
        const parsed = JSON.parse(cached);
        if (parsed?.principal?.role && Date.now() - (parsed.ts || 0) < 120000) {
          principal = parsed.principal;
        }
      }
    } catch (_) {}

    if (!principal) {
      try {
        const res = await fetch('/api/auth/me', { cache: 'no-store', credentials: 'same-origin' });
        if (res.ok) {
          const data = await res.json();
          if (data?.authenticated && data?.role) principal = data;
        }
      } catch (_) {}
    }

    const role = principal?.role || '';

    hosts.forEach((host) => {
      const active = host.getAttribute('data-active-workspace') || '';
      const nav = document.createElement('div');
      nav.className = 'ag-inst-bar';
      nav.setAttribute('role', 'navigation');
      nav.setAttribute('aria-label', 'Institutional Workspaces');

      const items = document.createElement('div');
      items.className = 'ag-inst-pills';
      for (const ws of WORKSPACES) {
        const a = document.createElement('a');
        a.href = ws.href;
        a.className = 'ag-inst-pill' + (ws.key === active ? ' is-active' : '');
        const locked = Array.isArray(ws.roles) && role && !ws.roles.includes(role);
        a.textContent = locked ? `${ws.label} 🔒` : ws.label;
        if (locked) a.title = `Requires ${ws.roles.join(' / ')} role`;
        items.appendChild(a);
      }

      const right = document.createElement('div');
      right.className = 'ag-inst-meta';
      if (principal?.authenticated && role) {
        const badge = document.createElement('span');
        badge.className = 'ag-inst-role';
        badge.textContent = principal.username ? `${role.toUpperCase()} · ${principal.username}` : role.toUpperCase();
        right.appendChild(badge);
      } else {
        const signIn = document.createElement('a');
        signIn.href = '/login';
        signIn.className = 'ag-inst-signin';
        signIn.textContent = 'Sign In';
        right.appendChild(signIn);
      }

      nav.appendChild(items);
      nav.appendChild(right);
      host.replaceChildren(nav);
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', mountShell, { once: true });
  } else {
    mountShell();
  }
})();
