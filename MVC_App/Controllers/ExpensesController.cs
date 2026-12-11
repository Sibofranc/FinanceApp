using Microsoft.AspNetCore.Mvc;
using MVC_App.Data;
using MVC_App.Models;
using Microsoft.EntityFrameworkCore;
using MVC_App.Data.Service;
using Microsoft.AspNetCore.Authorization;
using System.Security.Claims;

namespace MVC_App.Controllers
{
    [Authorize]
    public class ExpensesController : Controller
    {
        private readonly IExpensesService _expensesService;
        public ExpensesController(IExpensesService expensesService)
        {
            _expensesService = expensesService;
        }
        private string UserId => User.FindFirstValue(ClaimTypes.NameIdentifier)!;
        public async Task<IActionResult> Index()
        {
            var expenses = await _expensesService.GetAll(UserId);
            return View(expenses);
        }
        public IActionResult Create()
        {
            return View();
        }
        [HttpPost, ValidateAntiForgeryToken]
        public async Task<IActionResult> Create(Expense expense)
        {
            if (ModelState.IsValid) 
            {
                expense.UserId = UserId;
                await _expensesService.Add(expense);

                return RedirectToAction("Index");
            }
            return View(expense);
        }

        public IActionResult GetChart()
        {
            var data = _expensesService.GetChartData(UserId);
            return Json(data);
        }
    }
}
