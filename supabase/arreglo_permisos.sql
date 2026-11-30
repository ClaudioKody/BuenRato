-- Pegar en Supabase > SQL Editor > Run (se puede ejecutar más de una vez sin problema)
grant usage on schema public to anon, authenticated;
grant select, insert, update, delete on public.perfiles, public.mi_lista, public.resenas to authenticated;
grant usage, select on all sequences in schema public to authenticated;
