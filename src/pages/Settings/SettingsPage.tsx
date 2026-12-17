import React, { useEffect, useState } from 'react';
import { Card } from '../../components/common/Card';
import { useApp } from '../../context/AppContext';
import { useI18n } from '../../i18n';
import { notificationService } from '../../services';
import { NotificationStatus } from '../../types';
import { Languages, MessageSquare, Moon, Sun, Wifi } from 'lucide-react';

export const SettingsPage: React.FC = () => {
  const { settings, updateSettings } = useApp();
  const { t } = useI18n();
  const [notifStatus, setNotifStatus] = useState<NotificationStatus | null>(null);
  const [statusLoading, setStatusLoading] = useState(true);
  const [statusError, setStatusError] = useState(false);
  const [statusRetry, setStatusRetry] = useState(0);
  const [sensorKey, setSensorKey] = useState('');
  const [sendingTest, setSendingTest] = useState(false);
  const [testResult, setTestResult] = useState<string | null>(null);
  const [testError, setTestError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    notificationService
      .getStatus()
      .then((status) => {
        if (active) {
          setNotifStatus(status);
          setStatusLoading(false);
        }
      })
      .catch(() => {
        if (active) {
          setStatusError(true);
          setStatusLoading(false);
        }
      });
    return () => {
      active = false;
    };
  }, [statusRetry]);

  const refreshNotificationStatus = () => {
    setNotifStatus(null);
    setStatusLoading(true);
    setStatusError(false);
    setStatusRetry((retry) => retry + 1);
  };

  const handleSendTest = async () => {
    setSendingTest(true);
    setTestResult(null);
    setTestError(null);
    try {
      const res = await notificationService.sendTestMessage(sensorKey.trim() || undefined);
      if (res.sent) {
        setTestResult(t('Test WhatsApp message sent.'));
        setNotifStatus((prev) => ({
          configured: res.configured,
          lastSentAt: res.sentAt ?? prev?.lastSentAt ?? null,
          requiresApiKey: prev?.requiresApiKey,
        }));
      } else {
        setTestError(t(res.detail || 'Could not send test message.'));
      }
    } catch (err) {
      setTestError(err instanceof Error ? err.message : t('Could not send test message.'));
    } finally {
      setSendingTest(false);
    }
  };

  return (
    <div className="space-y-7 max-w-5xl mx-auto animate-print-hit">
      <div className="page-heading">
        <div className="font-mono text-xs font-bold text-[#2b2f8f] uppercase tracking-wider mb-1">
          {t('Preferences')}
        </div>
        <h2 className="text-2xl sm:text-4xl font-black text-[#161922] tracking-tight">
          {t('What Can I Change?')}
        </h2>
        <p className="text-sm text-[#585c6d] mt-1 font-medium">
          {t('Configure app language and mobile data saver options.')}
        </p>
      </div>

      <Card title={t('Appearance')} subtitle={t('Choose a comfortable color theme')}>
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 py-1">
          <div>
            <p className="font-extrabold text-[#161922] text-sm">{t('Theme')}</p>
            <p className="font-mono text-xs text-[#585c6d] mt-0.5">{t('Switch between light and dark display')}</p>
          </div>
          <div className="inline-flex self-start rounded-full border-2 border-[#161922] bg-[#f4efe6] p-1 shadow-[2px_2px_0_#161922]" role="group" aria-label={t('Theme')}>
            {(['light', 'dark'] as const).map((theme) => {
              const active = settings.theme === theme;
              const Icon = theme === 'light' ? Sun : Moon;
              const label = theme === 'light' ? 'Light' : 'Dark';
              return (
                <button
                  key={theme}
                  type="button"
                  aria-pressed={active}
                  aria-label={t(`${label} theme`)}
                  onClick={() => updateSettings({ theme })}
                  className={`inline-flex items-center gap-2 rounded-full px-4 py-2 font-mono text-xs font-bold uppercase tracking-wider transition-all duration-150 ${
                    active
                      ? 'bg-[#2b2f8f] text-white border-2 border-[#161922] shadow-[2px_2px_0_#161922]'
                      : 'text-[#161922] hover:bg-[#efe7d8] border-2 border-transparent'
                  }`}
                >
                  <Icon size={15} strokeWidth={2.5} />
                  <span>{t(label)}</span>
                </button>
              );
            })}
          </div>
        </div>
      </Card>

      <Card title={t('Display & Connectivity')} subtitle={t('Options for low-network field conditions')}>
        <div className="divide-y-2 divide-[#161922]/10">
          <div className="py-4 flex items-center justify-between gap-4">
            <div className="flex items-center gap-3.5">
              <div className="w-10 h-10 rounded-2xl bg-[#f4efe6] border-2 border-[#161922] text-[#161922] shadow-[2px_2px_0_#161922] flex items-center justify-center shrink-0">
                <Languages size={18} strokeWidth={2.3} />
              </div>
              <div>
                <p className="font-extrabold text-[#161922] text-sm">{t('App Language')}</p>
                <p className="font-mono text-xs text-[#585c6d] mt-0.5">{t('Select language for farm advice')}</p>
              </div>
            </div>
            <select
              value={settings.language}
              onChange={(event) => updateSettings({ language: event.target.value as 'en' | 'hi' })}
              aria-label={t('Select language for farm advice')}
              className="bg-[#fdfbf7] border-2 border-[#161922] font-mono font-bold text-[#161922] text-xs sm:text-sm rounded-full px-4 py-2 shadow-[2px_2px_0_#161922] focus:ring-2 focus:ring-[#2b2f8f] transition-all cursor-pointer"
            >
              <option value="en">English</option>
              <option value="hi">हिन्दी</option>
            </select>
          </div>

          <div className="py-4 flex items-center justify-between gap-4">
            <div className="flex items-center gap-3.5">
              <div className="w-10 h-10 rounded-2xl bg-[#f4efe6] border-2 border-[#161922] text-[#161922] shadow-[2px_2px_0_#161922] flex items-center justify-center shrink-0">
                <Wifi size={18} strokeWidth={2.3} />
              </div>
              <div>
                <p className="font-extrabold text-[#161922] text-sm">{t('Data Saver Mode')}</p>
                <p className="font-mono text-xs text-[#585c6d] mt-0.5">{t('Save mobile data on 2G/3G rural networks')}</p>
              </div>
            </div>
            <label className="relative inline-flex items-center cursor-pointer">
              <input
                type="checkbox"
                checked={settings.dataSaver}
                onChange={(event) => updateSettings({ dataSaver: event.target.checked })}
                className="sr-only peer"
                aria-label={t('Data Saver Mode')}
              />
              <div className="w-12 h-7 bg-[#f4efe6] border-2 border-[#161922] shadow-[2px_2px_0_#161922] peer-focus:outline-none rounded-full peer peer-checked:after:translate-x-5 peer-checked:after:border-[#161922] after:content-[''] after:absolute after:top-[4px] after:left-[4px] after:bg-[#161922] after:border-2 after:border-white after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-[#b6ff2e]" />
            </label>
          </div>
        </div>
      </Card>

      <Card title={t('WhatsApp Alerts')} subtitle={t('Critical farm warnings sent via Twilio WhatsApp')}>
        <div className="space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div className="flex items-center gap-3.5">
              <div className="w-10 h-10 rounded-2xl bg-[#f4efe6] border-2 border-[#161922] text-[#161922] shadow-[2px_2px_0_#161922] flex items-center justify-center shrink-0">
                <MessageSquare size={18} strokeWidth={2.3} />
              </div>
              <div>
                <p className="font-extrabold text-[#161922] text-sm">
                  {statusLoading
                    ? t('Loading WhatsApp status...')
                    : statusError
                      ? t('Could not load WhatsApp notification status.')
                      : notifStatus?.configured
                        ? t('Twilio WhatsApp configured')
                        : t('Twilio WhatsApp not configured')}
                </p>
                <p className="font-mono text-xs text-[#585c6d] mt-0.5">
                  {!statusLoading && !statusError && notifStatus?.lastSentAt
                    ? `${t('Last sent')}: ${new Date(notifStatus.lastSentAt).toLocaleString()}`
                    : !statusLoading && !statusError
                      ? t('No alerts sent yet')
                      : ''}
                </p>
              </div>
            </div>
            {statusError && (
              <button
                type="button"
                onClick={refreshNotificationStatus}
                disabled={statusLoading}
                className="press-btn text-xs self-start sm:self-auto disabled:opacity-50"
              >
                <span>{t('Retry status check')}</span>
              </button>
            )}
            <button
              type="button"
              onClick={handleSendTest}
              disabled={sendingTest || statusLoading || statusError || notifStatus?.configured !== true}
              className="press-btn press-btn-primary text-xs self-start sm:self-auto disabled:opacity-50"
            >
              <span>{t(sendingTest ? 'Sending...' : 'Send test message')}</span>
            </button>
          </div>

          {notifStatus?.requiresApiKey && (
            <div>
              <label className="block font-mono text-xs font-bold text-[#585c6d] mb-1">
                {t('Sensor API Key (X-Sensor-Key)')}
              </label>
              <input
                type="password"
                value={sensorKey}
                onChange={(e) => setSensorKey(e.target.value)}
                placeholder={t('Required to send test alert')}
                className="w-full sm:max-w-xs bg-[#f4efe6] border-2 border-[#161922] rounded-xl px-3 py-2 font-mono text-xs font-bold text-[#161922]"
              />
            </div>
          )}

          {testResult && (
            <p className="font-mono text-xs font-bold text-emerald-700">{testResult}</p>
          )}
          {testError && (
            <p className="font-mono text-xs font-bold text-[#c32a10]">{testError}</p>
          )}
        </div>
      </Card>
    </div>
  );
};

export default SettingsPage;
