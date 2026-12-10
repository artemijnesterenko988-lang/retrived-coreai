insert into storage.buckets (id, name, public, file_size_limit)
values ('user-files', 'user-files', false, 209715200)
on conflict (id) do update set public = false, file_size_limit = 209715200;

create policy "user_files_insert_own_folder"
on storage.objects for insert to authenticated
with check (bucket_id = 'user-files' and (storage.foldername(name))[1] = auth.uid()::text);

create policy "user_files_select_own_folder"
on storage.objects for select to authenticated
using (bucket_id = 'user-files' and (storage.foldername(name))[1] = auth.uid()::text);

create policy "user_files_delete_own_folder"
on storage.objects for delete to authenticated
using (bucket_id = 'user-files' and (storage.foldername(name))[1] = auth.uid()::text);
