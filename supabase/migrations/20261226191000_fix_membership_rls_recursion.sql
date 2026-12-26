drop policy if exists memberships_member on nynsa.memberships;

create policy memberships_member on nynsa.memberships for select to authenticated
using (user_id = auth.uid());
