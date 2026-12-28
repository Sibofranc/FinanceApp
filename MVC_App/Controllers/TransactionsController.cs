using System.Net;
using MVC_App.Models;
using MVC_App.Data.Service;
using Microsoft.AspNetCore.Mvc;

namespace MVC_App.Controllers
{
    public class TransactionsController : BankDataControllerBase
    {
        private const int PageSize = 25;
        public TransactionsController(BankDataClient bank, IApiKeyStore keys) : base(bank, keys) { }
        
        public async Task<IActionResult> Index(string? dateFrom, string? dateTo, string? category, int page = 1)
        {
            page = Math.Max(1, page);
            var vm = new TransactionsVm
            {
                DateFrom = dateFrom,
                DateTo = dateTo,
                Category = category,
                Page = page,
                Message = TempData["Message"] as string,
                Error = TempData["Error"] as string
            };
            var key = ApiKey;
            if (key == null) return View(vm);
            vm.Connected = true;

            try
            {
                var res = await Bank.GetTransactionsAsync(key, dateFrom, dateTo, category, PageSize + 1, (page - 1) * PageSize);
                vm.HasNext = res.Items.Count > PageSize;
                vm.Items = res.Items.Take(PageSize).ToList();
            }
            catch (BankDataException e) { vm.Error = Describe(e); }

            return View(vm);
        }

        [HttpPost, ValidateAntiForgeryToken]
        public async Task<IActionResult> Add(DateTime date, string? description, double amount, string? category, bool isExpense = true)
        {
            if (date == default || string.IsNullOrWhiteSpace(description) || amount <= 0)
            {
                TempData["Error"] = "Choose a date, enter a description, and enter an amountabove 0.";
                return RedirectToAction(nameof(Index));
            }
            try
            {
                var key = await EnsureKeyAsync();
                await Bank.AddTransactionAsync(key, date, description.Trim(),
                    isExpense ? -amount : amount, string.IsNullOrWhiteSpace(category) ? "Uncategorized" : category.Trim(),
                    "Manual");
                TempData["Message"] = "Transaction added.";
            }
            catch (BankDataException e) {  TempData["Error"] = Describe(e);}
            return RedirectToAction(nameof(Index));
        }

        [HttpPost, ValidateAntiForgeryToken]
        public async Task<IActionResult> Delete(int id, string? dateFrom, string? dateTo, string? category, int page = 1)
        {
            try
            {
                await Bank.DeleteTransactionAsync(ApiKey ?? "", id);
                TempData["Message"] = "Transaction deleted.";
            }
            catch (BankDataException e)
            {
                TempData["Error"] = e.Status == HttpStatusCode.Forbidden
                    ? "Imported transactions can't be deleted."
                    : Describe(e);
            }
            return RedirectToAction(nameof(Index), new {dateFrom, dateTo, category, page});
        }
    }
}
