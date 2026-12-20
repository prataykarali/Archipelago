-- Add sigirguest role to public.archipelago_role enum (SIGIR 2027 staging only)
ALTER TYPE public.archipelago_role ADD VALUE IF NOT EXISTS 'sigirguest';

-- Seed role_page_permissions for sigirguest (chat, library, graph_explorer allowed; admin blocked)
INSERT INTO public.role_page_permissions (role, page, allowed) VALUES
  ('sigirguest', 'chat', true),
  ('sigirguest', 'library', true),
  ('sigirguest', 'graph_explorer', true),
  ('sigirguest', 'admin', false)
ON CONFLICT (role, page) DO NOTHING;
