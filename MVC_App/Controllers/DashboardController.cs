using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;
using MVC_App.Models;
using MVC_App.Data.Service;
using Microsoft.AspNetCore.Identity;
namespace MVC_App.Controllers
{
    [Authorize]
    public class DashboardController : BankDataControllerBase
    {
        private readonly UserManager<ApplicationUser> _userManager;
        public DashboardController(BankDataClient bank, IApiKeyStore keys, UserManager<ApplicationUser> userManager) : base(bank, keys)
        {
            _userManager = userManager;
        }

        [HttpGet("/dashboard")]
        [ResponseCache(NoStore = true, Location = ResponseCacheLocation.None)]
        public async Task<IActionResult> Index()
        {
            var vm = new DashboardVM
            {
                Name = await FirstNameAsync(),
                SignedIn = true,
                Message = TempData["Message"] as string,
                Error = TempData["Error"] as string
            };

            var key = ApiKey;
            if (key == null) return View(vm);
            vm.Connected = true;

            try
            {
                var data = await Bank.GetDashboardAsync(key);
                var full = DashboardVM.FromApi(data, vm.Name, signedIn: true);
                full.Message = vm.Message;
                full.Error = vm.Error;
                return View(full);
            }
            catch (BankDataException e) { vm.Error = Describe(e); vm.Connected = ApiKey != null; }
            catch (HttpRequestException) { vm.Error = "Could not Reach the bank data service."; }
            return View(vm);
        }

        private async Task<string> FirstNameAsync()
        {
            var user = await _userManager.GetUserAsync(User);
            return user?.FullName?.Split(' ', StringSplitOptions.RemoveEmptyEntries).FirstOrDefault() ?? "";
        }
    }    
}
