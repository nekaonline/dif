/* نمودارها بر پایه Chart.js با پشتیبانی کامل راست‌به‌چپ و اعداد فارسی */
const instances = [];
const numberFmt = new Intl.NumberFormat('fa-IR', { maximumFractionDigits: 1 });

function cssVar(name, fallback = '') {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim() || fallback;
}

export function palette() {
  return [1, 2, 3, 4, 5, 6].map((index) => cssVar(`--chart-${index}`, '#0f766e'));
}

export function destroyAllCharts() {
  while (instances.length) {
    const chart = instances.pop();
    try {
      chart.destroy();
    } catch {
      /* noop */
    }
  }
}

function setupDefaults() {
  if (!window.Chart) return;
  const Chart = window.Chart;
  Chart.defaults.font.family = 'Vazirmatn, Tahoma, sans-serif';
  Chart.defaults.font.size = 10.5;
  Chart.defaults.color = '#64748b';
  Chart.defaults.plugins.legend.labels.usePointStyle = true;
  Chart.defaults.plugins.legend.labels.boxWidth = 8;
  Chart.defaults.plugins.legend.labels.boxHeight = 8;
  Chart.defaults.plugins.legend.labels.padding = 14;
  Chart.defaults.plugins.legend.rtl = true;
  Chart.defaults.plugins.legend.textDirection = 'rtl';
  Chart.defaults.plugins.tooltip.rtl = true;
  Chart.defaults.plugins.tooltip.textDirection = 'rtl';
  Chart.defaults.plugins.tooltip.backgroundColor = 'rgba(15, 23, 42, .92)';
  Chart.defaults.plugins.tooltip.padding = 10;
  Chart.defaults.plugins.tooltip.cornerRadius = 8;
  Chart.defaults.plugins.tooltip.titleFont = { family: 'Vazirmatn', size: 11.5, weight: '600' };
  Chart.defaults.plugins.tooltip.bodyFont = { family: 'Vazirmatn', size: 11 };
}

const valueLabelsPlugin = {
  id: 'valueLabels',
  afterDatasetsDraw(chart, _args, opts) {
    const { ctx } = chart;
    const meta = chart.getDatasetMeta(0);
    if (!meta || meta.hidden) return;
    const data = chart.data.datasets[0]?.data || [];
    if (data.length > 14) return;
    ctx.save();
    ctx.font = '600 10px Vazirmatn, Tahoma';
    ctx.fillStyle = '#475569';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'bottom';
    meta.data.forEach((element, index) => {
      const value = data[index];
      if (!value) return;
      const position = element.tooltipPosition();
      if (chart.options.indexAxis === 'y') {
        ctx.textAlign = 'right';
        ctx.textBaseline = 'middle';
        ctx.fillText(numberFmt.format(value), position.x + 6, position.y);
      } else {
        ctx.fillText(numberFmt.format(value), position.x, position.y - 6);
      }
    });
    ctx.restore();
  },
};

const centerTextPlugin = {
  id: 'centerText',
  afterDraw(chart, _args, opts) {
    if (!opts || opts.enabled === false) return;
    const dataset = chart.data.datasets[0];
    if (!dataset) return;
    const total = dataset.data.reduce((sum, value) => sum + (Number(value) || 0), 0);
    const { ctx } = chart;
    const meta = chart.getDatasetMeta(0);
    if (!meta.data.length) return;
    const { x, y } = meta.data[0];
    const radius = meta.data[0].outerRadius || 0;
    ctx.save();
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillStyle = '#0f172a';
    ctx.font = `700 ${Math.max(16, radius / 4.2)}px Vazirmatn, Tahoma`;
    ctx.fillText(numberFmt.format(total), x, y - 4);
    ctx.fillStyle = '#94a3b8';
    ctx.font = `500 ${Math.max(9, radius / 9)}px Vazirmatn, Tahoma`;
    ctx.fillText(opts.label || 'مجموع', x, y + radius / 4.6);
    ctx.restore();
  },
};

if (window.Chart) {
  window.Chart.register(valueLabelsPlugin, centerTextPlugin);
  setupDefaults();
}

function gridOptions() {
  return {
    y: {
      beginAtZero: true,
      border: { display: false },
      grid: { color: '#eef2f7', drawTicks: false },
      ticks: { precision: 0, padding: 8, callback: (value) => numberFmt.format(value) },
    },
    x: {
      border: { display: false },
      grid: { display: false },
      ticks: { padding: 6, autoSkip: true, maxRotation: 0 },
    },
  };
}

/**
 * رسم نمودار داخل یک عنصر.
 * kind: bar | line | doughnut | bar_horizontal
 */
export function drawChart(canvas, { kind = 'bar', labels = [], series = [], stacked = false, valueLabel = false }) {
  if (!window.Chart || !canvas) return null;
  const ctx = canvas.getContext('2d');
  const colors = palette();
  const isDoughnut = kind === 'doughnut' || kind === 'pie';

  let datasets;
  let chartType = kind === 'bar_horizontal' ? 'bar' : kind;
  if (isDoughnut) {
    chartType = 'doughnut';
    const values = series[0]?.data || [];
    datasets = [{
      data: values,
      backgroundColor: values.map((_, index) => series[0]?.colors?.[index] || colors[index % colors.length]),
      borderColor: '#fff',
      borderWidth: 2,
      hoverOffset: 6,
    }];
  } else {
    datasets = series.map((item, index) => {
      const color = item.color || colors[index % colors.length];
      const base = {
        label: item.label || '',
        data: item.data || [],
        backgroundColor: chartType === 'line' ? `${color}22` : color,
        borderColor: color,
        borderWidth: chartType === 'line' ? 2.4 : 0,
        borderRadius: chartType === 'bar' ? 6 : 0,
        maxBarThickness: 34,
        tension: 0.35,
        pointRadius: chartType === 'line' ? 2.8 : 0,
        pointHoverRadius: 5,
        pointBackgroundColor: '#fff',
        pointBorderColor: color,
        pointBorderWidth: 2,
        fill: false,
        datalabels: false,
      };
      if (stacked && chartType === 'bar') base.maxBarThickness = 40;
      return base;
    });
  }

  const options = {
    responsive: true,
    maintainAspectRatio: false,
    animation: { duration: 500 },
    layout: { padding: { top: 12, right: 8, left: 8, bottom: 4 } },
    interaction: { mode: 'index', intersect: false },
    indexAxis: kind === 'bar_horizontal' ? 'y' : 'x',
    plugins: {
      legend: {
        display: datasets.length > 1 || isDoughnut,
        position: 'bottom',
        rtl: true,
        labels: { textDirection: 'rtl', generateLabels(chart) {
          const base = window.Chart.defaults.plugins.legend.labels.generateLabels(chart);
          return base.map((item) => ({ ...item, textDirection: 'rtl' }));
        } },
      },
      tooltip: {
        rtl: true,
        textDirection: 'rtl',
        callbacks: {
          label(context) {
            const label = context.dataset.label ? `${context.dataset.label}: ` : '';
            const value = context.parsed[context.parsed.y !== undefined && chartType !== 'doughnut' ? 'y' : 'x']
              ?? context.parsed;
            const numeric = typeof value === 'number' ? value : context.raw;
            return `${label}${numberFmt.format(numeric ?? 0)}`;
          },
        },
      },
      valueLabels: { enabled: valueLabel && !isDoughnut },
      centerText: {
        enabled: isDoughnut,
        label: series[0]?.centerLabel || 'مجموع',
      },
    },
    scales: isDoughnut ? {} : { ...gridOptions(), x: { ...gridOptions().x, stacked }, y: { ...gridOptions().y, stacked } },
  };

  if (kind === 'bar' && valueLabel) options.plugins.valueLabels.enabled = true;
  if (kind === 'bar_horizontal') {
    options.scales = {
      x: { beginAtZero: true, border: { display: false }, grid: { color: '#eef2f7' }, ticks: { precision: 0, callback: (v) => numberFmt.format(v) } },
      y: { border: { display: false }, grid: { display: false }, ticks: { padding: 6 } },
    };
    options.plugins.legend.display = false;
  }
  if (kind === 'doughnut') {
    options.cutout = '62%';
    options.plugins.legend.position = 'bottom';
  }

  const chart = new window.Chart(ctx, { type: chartType, data: { labels, datasets }, options });
  instances.push(chart);
  return chart;
}

export function drawChartIn(container, config) {
  if (!container) return null;
  container.innerHTML = '<canvas></canvas>';
  const canvas = container.querySelector('canvas');
  return drawChart(canvas, config);
}

export default { drawChart, drawChartIn, destroyAllCharts, palette };
