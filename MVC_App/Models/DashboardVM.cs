using MVC_App.Data.Service;

namespace MVC_App.Models
{
    public class DashboardVM
    {
        public string Name { get; set; } = "";
        public bool SignedIn { get; set; }
        public bool Connected { get; set; }
        public bool HasData { get; set; }
        public string? Message { get; set; }
        public string? Error { get; set; }
        public string Period { get; set; } = "";
        public decimal NetWorth {  get; set; }
        public decimal PreviousNetWorth {  get; set; }
        public decimal Income { get; set; }
        public decimal Expenses { get; set; }
        public decimal MonthlySurplus { get; set; }
        public List<BudgetLine> Budget { get; set; } = new();
        public List<EconomicFactor> Factors { get; set; } = new();
        public List<Scenario> Scenarios { get; set; } = new();
        public int AccountCount { get; set; }
        public int TransactionCount { get; set; }
        public  List<Tx> RecentTransactions { get; set; } = new();
        public ForecastInfo? Forecast {  get; set; }
        public ChartData? Charts { get; set; }
        public decimal NetWorthChange => NetWorth - PreviousNetWorth;
        public decimal? SavingsRate => Income > 0 ? MonthlySurplus / Income * 100 : null;
        public IEnumerable<BudgetLine> BudgetsNeedingAttention => Budget.Where(b => b.Status is "over" or "at_risk");

        public static DashboardVM FromApi(DashboardData d, string name, bool signedIn)
        {
            var vm = new DashboardVM { Name = name, SignedIn = signedIn , Connected = true };
            if (!d.HasData || d.Summary is null || d.Prediction is null) return vm;

            var s = d.Summary;
            var p = d.Prediction;

            vm.HasData = true;
            vm.Period = s.Month;
            vm.NetWorth = d.Balance;
            vm.PreviousNetWorth = d.Balance - s.Net;
            vm.Income = s.TotalIncome;
            vm.Expenses = s.TotalSpent;
            vm.MonthlySurplus = s.Net;
            vm.AccountCount = d.AccountCount;
            vm.TransactionCount = d.TransactionCount;
            vm.RecentTransactions = d.RecentTransactions ?? new List<Tx>();

            var forecast = p.Categories.ToDictionary(c => c.Category);
            vm.Budget = s.Categories.Where(c => c.Budget is > 0).Select(c =>
            {
                forecast.TryGetValue(c.Category, out var f);
                return new BudgetLine
                {
                    Category = c.Category,
                    Limit = c.Budget!.Value,
                    Spent = c.Spent,
                    Projected = f?.Projected,
                    Status = f?.Status ?? (c.OverBudget ? "over" : "ok")
                };
            }).OrderByDescending(b => b.PercentUsed).ToList();

            vm.Forecast = new ForecastInfo
            {
                Confidence = p.Confidence,
                ProjectedSpend = p.Totals.ProjectedSpend,
                NextMonth = p.NextMonth.Month,
                NextMonthSpend = p.NextMonth.ProjectedSpend,
                NextMonthNet = p.NextMonth.ProjectedNet
            };
            vm.Charts = BuildCharts(d);
            return vm;
        }

        private static ChartData BuildCharts(DashboardData d)
        {
            var spending = d.Summary!.Categories.Where(c => c.Spent > 0)
                .OrderByDescending(c => c.Spent).ToList();
            var labels = spending.Take(6).Select(c => c.Category).ToList();
            var values = spending.Take(6).Select(c => c.Spent).ToList();
            var other = spending.Skip(6).Sum(c => c.Spent);
            if (other > 0) { labels.Add("Other"); values.Add(other); }

            var trend = d.Trend ?? new List<TrendPoint>();
            return new ChartData(labels, values, trend.Select(t => t.Month).ToList(), trend.Select(t => t.Income).ToList(),
                trend.Select(t => t.Spent).ToList());
        }
    }

    public class BudgetLine
    {
        public string Category { get; set; } = "";
        public decimal Limit { get; set; }
        public decimal Spent { get; set; }
        public decimal? Projected { get; set; }
        public string Status { get; set; } = "";
        public decimal Remaining => Limit - Spent;
        public bool IsOver => Spent > Limit;
        public int PercentUsed => Limit > 0 ? (int)Math.Min(100, Spent / Limit * 100) : 0;
        public string BarClass => IsOver ? "bg-danger" : PercentUsed >= 80 ? "bg-warning" : "bg-success";
    }

    public class ForecastInfo
    {
        public string Confidence { get; set; } = "";
        public decimal ProjectedSpend { get; set; }
        public string NextMonth { get; set; } = "";
        public decimal NextMonthSpend { get; set; }
        public decimal NextMonthNet {  get; set; }
    }

    public class EconomicFactor
    {
        public string Name { get; set; } = "";
        public string Value { get; set; } = "";
        public string Note { get; set; } = "";
    }

    public class Scenario
    {
        public string Id { get; set; } = "";
        public string Label { get; set; } = "";
        public double Ret { get; set; }
        public double Inf { get; set; }
        public double Income { get; set; }

    }

    public record ChartData(
        List<string> CategoryLabels, List<decimal> CategoryValues, List<string> TrendsMonths,
        List<decimal> TrendIncome, List<decimal> TrendSpent);
}
