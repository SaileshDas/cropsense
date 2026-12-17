import React from 'react';
import { useI18n } from '../../i18n';
import { SoilSensorReading } from '../../types';

interface SoilMoistureChartProps {
  readings: SoilSensorReading[];
  stressThreshold?: number;
}

export const SoilMoistureChart: React.FC<SoilMoistureChartProps> = ({
  readings,
  stressThreshold = 35,
}) => {
  const { t } = useI18n();

  const points = [...readings]
    .reverse()
    .filter(
      (item): item is SoilSensorReading & { moisturePercent: number } =>
        item.moisturePercent !== null &&
        item.moisturePercent !== undefined &&
        Number.isFinite(item.moisturePercent),
    );

  if (points.length < 2) {
    return (
      <div className="rounded-2xl border-2 border-dashed border-[#161922]/30 bg-[#f4efe6] px-4 py-5 text-center font-mono text-xs font-bold text-[#585c6d]">
        {t('Calibrate the sensor to view the soil moisture history chart.')}
      </div>
    );
  }

  const width = 600;
  const height = 200;
  const padLeft = 42;
  const padRight = 18;
  const padTop = 18;
  const padBottom = 28;
  const plotW = width - padLeft - padRight;
  const plotH = height - padTop - padBottom;

  const timestamps = points.map((point) => Date.parse(point.receivedAt));
  const firstTimestamp = Math.min(...timestamps);
  const timestampRange = Math.max(...timestamps) - firstTimestamp;
  const useElapsedTime = timestamps.every(Number.isFinite) && timestampRange > 0;
  const toX = (idx: number) => {
    const position = useElapsedTime
      ? (timestamps[idx] - firstTimestamp) / timestampRange
      : idx / (points.length - 1);
    return padLeft + position * plotW;
  };
  const toY = (pct: number) => {
    const clamped = Math.max(0, Math.min(100, pct));
    return padTop + ((100 - clamped) / 100) * plotH;
  };

  const polylinePoints = points
    .map((pt, idx) => `${toX(idx).toFixed(1)},${toY(pt.moisturePercent).toFixed(1)}`)
    .join(' ');

  const thresholdY = toY(stressThreshold);
  const firstTime = new Date(points[0].receivedAt).toLocaleTimeString([], {
    hour: '2-digit',
    minute: '2-digit',
  });
  const lastTime = new Date(points[points.length - 1].receivedAt).toLocaleTimeString([], {
    hour: '2-digit',
    minute: '2-digit',
  });

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h4 className="font-mono text-xs font-bold uppercase tracking-wider text-[#585c6d]">
          {t('Soil Moisture History')}
        </h4>
        <div className="flex items-center gap-3 font-mono text-[11px] font-bold text-[#585c6d]">
          <span className="inline-flex items-center gap-1.5">
            <span className="inline-block w-4 border-t-2 border-dashed border-[#c32a10]" />
            {t('Stress threshold')}: {stressThreshold}%
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="inline-block w-2.5 h-2.5 rounded-full bg-[#ff5a36] border border-[#161922]" />
            {t('Below threshold')}
          </span>
        </div>
      </div>

      <div className="rounded-2xl border-2 border-[#161922] bg-[#fdfbf7] p-3 shadow-[2px_2px_0_#161922]">
        <svg
          viewBox={`0 0 ${width} ${height}`}
          className="w-full h-44 sm:h-52 overflow-visible"
          role="img"
          aria-label={t('Soil Moisture History')}
        >
          {[0, 25, 50, 75, 100].map((tick) => {
            const y = toY(tick);
            return (
              <g key={tick}>
                <line
                  x1={padLeft}
                  y1={y}
                  x2={width - padRight}
                  y2={y}
                  stroke="#161922"
                  strokeOpacity={0.12}
                  strokeWidth={1}
                />
                <text
                  x={padLeft - 8}
                  y={y + 4}
                  textAnchor="end"
                  className="fill-[#585c6d] font-mono text-[10px] font-bold"
                >
                  {tick}%
                </text>
              </g>
            );
          })}

          <line
            x1={padLeft}
            y1={thresholdY}
            x2={width - padRight}
            y2={thresholdY}
            stroke="#c32a10"
            strokeWidth={1.75}
            strokeDasharray="6 4"
          />

          <polyline
            fill="none"
            stroke="#2b2f8f"
            strokeWidth={2.5}
            strokeLinejoin="round"
            strokeLinecap="round"
            points={polylinePoints}
          />

          {points.map((pt, idx) => {
            const cx = toX(idx);
            const cy = toY(pt.moisturePercent);
            const stressed = pt.moisturePercent < stressThreshold;
            const timeLabel = new Date(pt.receivedAt).toLocaleTimeString();
            return (
              <circle
                key={pt.id ?? `${pt.receivedAt}-${idx}`}
                cx={cx}
                cy={cy}
                r={4}
                fill={stressed ? '#ff5a36' : '#2b2f8f'}
                stroke="#161922"
                strokeWidth={1.5}
              >
                <title>{`${timeLabel}: ${pt.moisturePercent}%`}</title>
              </circle>
            );
          })}

          <text
            x={padLeft}
            y={height - 6}
            textAnchor="start"
            className="fill-[#585c6d] font-mono text-[10px] font-bold"
          >
            {firstTime}
          </text>
          <text
            x={width - padRight}
            y={height - 6}
            textAnchor="end"
            className="fill-[#585c6d] font-mono text-[10px] font-bold"
          >
            {lastTime}
          </text>
        </svg>
      </div>
    </div>
  );
};
