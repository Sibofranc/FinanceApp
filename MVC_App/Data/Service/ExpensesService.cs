using MVC_App.Models;
using Microsoft.EntityFrameworkCore;

namespace MVC_App.Data.Service
{
    public class ExpensesService : IExpensesService
    {
        private readonly FinanceAppContext _context;
        public ExpensesService(FinanceAppContext context)
        {
            _context = context;
        }

        public async Task Add(Expense expense)
        {
            _context.Expenses.Add(expense);
            await _context.SaveChangesAsync();

        }

        public async Task<IEnumerable<Expense>> GetAll(string userId)
        {
            var expenses = await _context.Expenses.ToListAsync();
            return expenses;
        }

        public IQueryable GetChartData(string userId)
        {
            var data = _context.Expenses
                .GroupBy(x => x.Category)
                .Select(g => new
                {
                    category = g.Key,
                    total = g.Sum(e => e.Amount)
                });
            return data;
        }
    }
}
