using Microsoft.AspNetCore.Mvc;
using MVC_App.Models;
using MVC_App.Data.Service;

namespace MVC_App.Controllers
{
    public class BudgetController : BankDataControllerBase
    {
        public BudgetController(BankDataClient bank, IApiKeyStore keys) : base(bank, keys) { }
        public async Task<IActionResult> Index() => View(await BuildAsync(null));

        //Upload and Preview
        [HttpPost, ValidateAntiForgeryToken, RequestSizeLimit(5 * 1024 * 1024)]
        public async Task<IActionResult> Upload(IFormFile? file, string? account)
        {
            if (file == null || file.Length == 0)
            {
                var empty = await BuildAsync(null);
                empty.Error = "Choose a CSV, XML or XLS file first.";
                return View("Index", empty);
            }
            try
            {
                var key = await EnsureKeyAsync();
                var name = string.IsNullOrWhiteSpace(account) ? "Checking" : account.Trim();
                var preview = await Bank.PreviewImportAsync(key, file, name);
                return View("Index", await BuildAsync(preview));
            }
            catch (BankDataException e)
            {
                var vm = await BuildAsync(null);
                vm.Error = e.Status == System.Net.HttpStatusCode.BadRequest
                    ? "That file could not be read. Check that it is a CSV, XML or XLS bank export."
                    : Describe(e);
                return View("Index", vm);
            }
        }

        //Saving the uploads
        [HttpPost, ValidateAntiForgeryToken]
        public async Task<IActionResult> Save(string token)
        {
            try
            {
                var r = await Bank.CommitImportAsync(ApiKey ?? "", token);
                TempData["Message"] = $"Saved {r.Imported} records ({r.DuplicatesSkipped} duplicates skipped).";
                return RedirectToAction(nameof(Index));
            }
            catch(BankDataException e) 
            {
                var vm = await BuildAsync(null);
                vm.Error = Describe(e);
                return View("Index", vm);
            }
        }

        [HttpPost, ValidateAntiForgeryToken]
        public async Task<IActionResult> Discard(string token)
        {
            try { await Bank.DiscardImportAsync(ApiKey ?? "", token); } 
            catch (BankDataException) { }
            TempData["Message"] = "Upload discarded. Nothing was saved.";
            return RedirectToAction(nameof(Index));
        }

        [HttpPost, ValidateAntiForgeryToken]
        public async Task<IActionResult> SetBudget(string category, decimal limit)
        {
            try
            {
                await Bank.SetBudgetAsync(await EnsureKeyAsync(), category.Trim(), limit);
                TempData["Message"] = $"Budget for {category.Trim()} saved.";
            }
            catch (BankDataException e)
            {
                TempData["Error"] = Describe(e);
            }
            return RedirectToAction(nameof(Index));
        }

        //Page Model
        private async Task<BudgetVm> BuildAsync(ImportPreview? preview)
        {
            var vm = new BudgetVm
            {
                Preview = preview,
                Message = TempData["Message"] as string,
                Error = TempData["Error"] as string
            };
            var key = ApiKey;
            if (key == null) return vm;
            vm.Connected = true;
            try
            {
                var s = await Bank.GetSummaryAsync(key);
                vm.Month = s.Month;
                vm.Categories = s.Categories;
            }
            catch (BankDataException) { }
            return vm;
        }
        
    }
}
