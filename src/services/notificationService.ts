import { NotificationStatus, NotificationTestResponse } from '../types';
import { apiGet, apiPost } from './apiClient';

export const notificationService = {
  async getStatus(): Promise<NotificationStatus> {
    return apiGet<NotificationStatus>('notifications/status');
  },
  async sendTestMessage(apiKey?: string): Promise<NotificationTestResponse> {
    const headers = apiKey ? { 'X-Sensor-Key': apiKey } : undefined;
    return apiPost<NotificationTestResponse>('notifications/test', {}, headers);
  },
};
