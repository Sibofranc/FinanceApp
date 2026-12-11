using MVC_App.Models;

namespace MVC_App.Data.Service
{
    public interface IExpensesService
    {
        Task<IEnumerable<Expense>> GetAll(string userId);
        Task Add(Expense expense);
        IQueryable GetChartData(string userId);
    }
}
