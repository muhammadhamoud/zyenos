import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Counts } from '../../core/models';
import { DataOpsDay, DataOpsOverview, DataOpsRequests } from './dataops.models';

@Injectable({ providedIn: 'root' })
export class DataOpsApi {
  private http = inject(HttpClient);
  private base = '/api/app/dataops';
  overview(days: number) { return this.http.get<DataOpsOverview>(`${this.base}/`, { params: { days } }); }
  day(pk: number, date: string) { return this.http.get<DataOpsDay>(`${this.base}/day/${pk}/${date}/`); }
  upload(pk: number, date: string, form: FormData) { return this.http.post<{ file_name: string; business_date: string }>(`${this.base}/day/${pk}/${date}/upload/`, form); }
  requestReload(pk: number, date: string, message: string) { return this.http.post<{ counts: Counts }>(`${this.base}/day/${pk}/${date}/request/`, { message }); }
  resolve(pk: number, date: string, request: number, action: 'done' | 'declined', note: string) {
    return this.http.post<{ counts: Counts }>(`${this.base}/day/${pk}/${date}/resolve/`, { request, action, note });
  }
  requests(status: string, page: number) { return this.http.get<DataOpsRequests>(`${this.base}/requests/`, { params: { status, page } }); }
}
