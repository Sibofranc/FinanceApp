using MVC_App.Models;
using Microsoft.EntityFrameworkCore;

namespace MVC_App.Data.Service

{
    public interface IDashboardService
    {
        Task<DashboardViewModel> BuildAsync(string userId, string displayName);

    }

    public interface IEconomicDataService
    {
        Task<EconomicSnapshot> GetCurrentAsync();
    }
    public class EconomicDataService : IEconomicDataService
    {
        public Task<EconomicSnapshot> GetCurrentAsync() =>
            Task.FromResult(new EconomicSnapshot(4.25, 3.1, 5.0));
    }
    public record EconomicSnapshot(double PolicyRate, double Inflation, double ExpectedReturn);
    public class DashboardService : IDashboardService
    {
        private readonly FinanceAppContext _db;
        private readonly IEconomicDataService _econ;
        public DashboardService(FinanceAppContext db, IEconomicDataService econ)
        {
            _db = db;
            _econ = econ;
        }
        public async Task<DashboardViewModel> BuildAsync(string userId, string displayName)
        {
            var monthStart = new DateTime(DateTime.UtcNow.Year, 
                DateTime.UtcNow.Month, 1);
            var accounts = await _db.Accounts.Where(a => a.UserId == userId).ToListAsync();
            var categories = await _db.BudgetCategories.Where(c => c.UserId == userId).ToListAsync();
            var spendByCategory = await _db.Transactions.Where(t => t.UserId == userId && t.Date >= monthStart && t.Amount < 0)
                .GroupBy(t => t.CategoryId)
                .Select(g => new { g.Key, Total = -g.Sum(t => t.Amount) })
                .ToDictionaryAsync(x => x.Key, x => x.Total);
            var income = await _db.Transactions.Where(t => t.UserId == userId && t.Date >= monthStart && t.Amount > 0)
                .SumAsync(t => (double?)t.Amount) ?? 0;

            var econ = await _econ.GetCurrentAsync();
            var spent = spendByCategory.Values.Sum();

            return new DashboardViewModel
            {
                Name = displayName,
                Period = monthStart.ToString("MMMM yyyy"),
                NetWorth = accounts.Sum(a => a.Balance),
                PreviousNetWorth = accounts.Sum(a => a.Balance),
                Income = income,
                Expenses = spent,
                MonthlySurplus = income - spent,
                Budget = categories.Select(c => new BudgetLine
                {
                    Category = c.Name,
                    Limit = c.MonthlyLimit,
                    Spent = spendByCategory.GetValueOrDefault(c.Id)
                }).ToList(),
                Factors =
                {
                    new() {Name = "Policy interest rate", Value = $"{econ.PolicyRate:0.##}%",
                    Note = "Affects savings yield"},
                    new() {Name = "Inflation (annual)", Value = $"{econ.Inflation:0.##}%",
                    Note = "Reduces buying power"},
                },
                Scenarios =
                {
                    new() {Id = "base", Label = "Current conditions",
                    Ret = econ.ExpectedReturn, Inf = econ.Inflation},
                    new() {Id = "high", Label = "Rates stay high", 
                    Ret = econ.ExpectedReturn - 0.8, Inf = econ.Inflation - 0.7},
                    new() {Id = "slow", Label = "Slowdown", Ret = 2, Inf = 2, Income = -0.15},

                }
            };
        }
    }
}
