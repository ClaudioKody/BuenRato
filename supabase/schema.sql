-- Buen Rato · esquema para Supabase (pegar completo en SQL Editor y ejecutar una vez)
-- Cada usuario solo ve y modifica SUS filas (Row Level Security). El catalogo vive en el codigo.

create table if not exists public.perfiles (
  id uuid primary key references auth.users(id) on delete cascade,
  nombre text not null,
  generos_favoritos text[] not null default '{}',
  formatos_favoritos text[] not null default '{}',
  plan text not null default 'gratuito',
  creado timestamptz not null default now()
);

create table if not exists public.mi_lista (
  id bigint generated always as identity primary key,
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  contenido_id int not null,
  estado text not null default 'pendiente' check (estado in ('pendiente','en curso','terminado')),
  agregado timestamptz not null default now(),
  unique (user_id, contenido_id)
);

create table if not exists public.resenas (
  id bigint generated always as identity primary key,
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  contenido_id int not null,
  puntuacion smallint not null check (puntuacion between 1 and 5),
  comentario text not null default '' check (char_length(comentario) <= 300),
  fecha timestamptz not null default now(),
  unique (user_id, contenido_id)
);

-- Perfil automatico al registrarse
create or replace function public.crear_perfil() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  insert into public.perfiles (id, nombre)
  values (new.id, coalesce(nullif(new.raw_user_meta_data->>'nombre',''), new.email));
  return new;
end $$;
drop trigger if exists al_crear_usuario on auth.users;
create trigger al_crear_usuario after insert on auth.users
  for each row execute function public.crear_perfil();

-- Seguridad por fila
alter table public.perfiles enable row level security;
alter table public.mi_lista enable row level security;
alter table public.resenas  enable row level security;

drop policy if exists perfil_propio_leer on public.perfiles;
drop policy if exists perfil_propio_editar on public.perfiles;
create policy perfil_propio_leer   on public.perfiles for select using (auth.uid() = id);
create policy perfil_propio_editar on public.perfiles for update using (auth.uid() = id) with check (auth.uid() = id);

drop policy if exists lista_propia on public.mi_lista;
create policy lista_propia on public.mi_lista for all using (auth.uid() = user_id) with check (auth.uid() = user_id);

drop policy if exists resenas_propias on public.resenas;
create policy resenas_propias on public.resenas for all using (auth.uid() = user_id) with check (auth.uid() = user_id);

-- Resumen publico de la comunidad (solo cantidad y promedio; no expone usuarios ni comentarios)
create or replace view public.resumen_resenas as
  select contenido_id, count(*)::int as cantidad, round(avg(puntuacion)::numeric, 2) as promedio
  from public.resenas group by contenido_id;
grant select on public.resumen_resenas to anon, authenticated;


-- Permisos de la API (proyectos nuevos de Supabase no los dan solos). RLS sigue limitando a cada usuario.
grant usage on schema public to anon, authenticated;
grant select, insert, update, delete on public.perfiles, public.mi_lista, public.resenas to authenticated;
grant usage, select on all sequences in schema public to authenticated;
