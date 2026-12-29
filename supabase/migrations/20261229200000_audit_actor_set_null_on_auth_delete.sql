alter table nynsa.audit_events
  drop constraint if exists audit_events_actor_id_fkey;

alter table nynsa.audit_events
  add constraint audit_events_actor_id_fkey
  foreign key (actor_id)
  references auth.users(id)
  on delete set null;
