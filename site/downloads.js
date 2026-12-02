const formatCount = new Intl.NumberFormat();
const formatAverage = new Intl.NumberFormat(undefined, { maximumFractionDigits: 1 });
const formatMonth = new Intl.DateTimeFormat(undefined, {
  year: "numeric", month: "long", timeZone: "UTC",
});
const dayMilliseconds = 86_400_000;

function display(history) {
  const entries = Object.entries(history).sort(([a], [b]) => a.localeCompare(b));
  if (!entries.length) throw new Error("No recorded dates");

  const months = new Map();
  let total = 0;
  for (const [day, count] of entries) {
    total += count;
    const month = day.slice(0, 7);
    const summary = months.get(month) ?? { total: 0, days: 0 };
    summary.total += count;
    summary.days += 1;
    months.set(month, summary);
  }

  const first = entries[0][0];
  const last = entries.at(-1)[0];
  const end = Date.parse(last);
  document.querySelector("#cumulative").textContent = formatCount.format(total);
  for (const days of [7, 30]) {
    const window = entries.filter(([day]) => Date.parse(day) > end - days * dayMilliseconds);
    const average = window.reduce((sum, [, count]) => sum + count, 0) / window.length;
    document.querySelector(`#average-${days}`).textContent =
      `${formatAverage.format(average)} (${window.length}/${days} days)`;
  }
  document.querySelector("#summary").textContent =
    `Recorded dates span ${first} to ${last} (UTC). Averages end on the latest recorded date and use only recorded days. Missing dates are unknown.`;

  const table = document.querySelector("#months");
  for (const [month, summary] of [...months].reverse()) {
    const [year, number] = month.split("-").map(Number);
    const daysInMonth = new Date(Date.UTC(year, number, 0)).getUTCDate();
    const row = table.insertRow();
    const label = document.createElement("th");
    label.scope = "row";
    label.textContent = formatMonth.format(new Date(`${month}-01T00:00:00Z`));
    row.append(label);
    row.insertCell().textContent = formatCount.format(summary.total);
    row.insertCell().textContent = `${summary.days} / ${daysInMonth}`;
  }

  document.querySelector("#dashboard").hidden = false;
  document.querySelector("#status").hidden = true;
}

try {
  const response = await fetch("downloads.json");
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  display(await response.json());
} catch {
  document.querySelector("#status").textContent =
    "Download history could not load. The daily JSON is linked below.";
}
