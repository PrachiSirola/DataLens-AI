import {
  BarChart,
  Bar,
  LineChart,
  Line,
  PieChart,
  Pie,
  Cell,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from "recharts";

/* Green-centric palette */
const COLORS = [
  "#10b981", // emerald-500
  "#059669", // emerald-600
  "#34d399", // emerald-400
  "#6ee7b7", // emerald-300
  "#064e3b", // emerald-900
  "#0d9488", // teal-600
  "#14b8a6", // teal-500
  "#2dd4bf", // teal-400
  "#0ea5e9", // sky-500
  "#8b5cf6", // violet-500
];

const CUSTOM_TOOLTIP_STYLE = {
  backgroundColor: "rgba(255,255,255,0.92)",
  border: "1px solid #d1fae5",
  borderRadius: "12px",
  padding: "8px 12px",
  boxShadow: "0 4px 12px rgba(0,0,0,0.08)",
  fontSize: "12px",
};

export default function QueryChart({ chart, data }) {
  if (!chart || !data || data.length === 0) return null;

  const { type, x_key, y_keys, x_label, y_label } = chart;
  const keys = y_keys || [Object.keys(data[0]).find((k) => k !== x_key)];

  const commonAxisProps = {
    tick: { fontSize: 11, fill: "#64748b" },
    axisLine: { stroke: "#e2e8f0" },
    tickLine: false,
  };

  if (type === "pie") {
    const nameKey = x_key || Object.keys(data[0])[0];
    const valueKey = keys[0] || Object.keys(data[0])[1];

    return (
      <ResponsiveContainer width="100%" height={280}>
        <PieChart>
          <Pie
            data={data}
            dataKey={valueKey}
            nameKey={nameKey}
            cx="50%"
            cy="50%"
            outerRadius={100}
            innerRadius={40}
            paddingAngle={2}
            label={({ name, percent }) =>
              `${name} ${(percent * 100).toFixed(0)}%`
            }
            labelLine={{ stroke: "#94a3b8" }}
          >
            {data.map((_, i) => (
              <Cell key={i} fill={COLORS[i % COLORS.length]} />
            ))}
          </Pie>
          <Tooltip contentStyle={CUSTOM_TOOLTIP_STYLE} />
          <Legend wrapperStyle={{ fontSize: "11px" }} />
        </PieChart>
      </ResponsiveContainer>
    );
  }

  if (type === "line") {
    return (
      <ResponsiveContainer width="100%" height={280}>
        <LineChart data={data}>
          <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
          <XAxis dataKey={x_key} {...commonAxisProps} label={x_label ? { value: x_label, position: "insideBottom", offset: -5, fontSize: 11, fill: "#94a3b8" } : undefined} />
          <YAxis {...commonAxisProps} label={y_label ? { value: y_label, angle: -90, position: "insideLeft", fontSize: 11, fill: "#94a3b8" } : undefined} />
          <Tooltip contentStyle={CUSTOM_TOOLTIP_STYLE} />
          {keys.length > 1 && <Legend wrapperStyle={{ fontSize: "11px" }} />}
          {keys.map((key, i) => (
            <Line
              key={key}
              type="monotone"
              dataKey={key}
              stroke={COLORS[i % COLORS.length]}
              strokeWidth={2}
              dot={{ r: 3, fill: COLORS[i % COLORS.length] }}
              activeDot={{ r: 5 }}
            />
          ))}
        </LineChart>
      </ResponsiveContainer>
    );
  }

  /* Default: bar chart */
  return (
    <ResponsiveContainer width="100%" height={280}>
      <BarChart data={data}>
        <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
        <XAxis dataKey={x_key} {...commonAxisProps} label={x_label ? { value: x_label, position: "insideBottom", offset: -5, fontSize: 11, fill: "#94a3b8" } : undefined} />
        <YAxis {...commonAxisProps} label={y_label ? { value: y_label, angle: -90, position: "insideLeft", fontSize: 11, fill: "#94a3b8" } : undefined} />
        <Tooltip contentStyle={CUSTOM_TOOLTIP_STYLE} />
        {keys.length > 1 && <Legend wrapperStyle={{ fontSize: "11px" }} />}
        {keys.map((key, i) => (
          <Bar
            key={key}
            dataKey={key}
            fill={COLORS[i % COLORS.length]}
            radius={[4, 4, 0, 0]}
          />
        ))}
      </BarChart>
    </ResponsiveContainer>
  );
}
