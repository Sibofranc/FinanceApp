using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;
using MVC_App.Models;
using MVC_App.Data.Service;
using Microsoft.AspNetCore.Identity;
namespace MVC_App.Controllers
{
    [Authorize]
    public class DashboardController : Controller
    {
        [HttpGet("/dashboard")]
        [ResponseCache(NoStore = true, Location = ResponseCacheLocation.None)]
        public IActionResult Index() => View("~/Views/Account/Dashboard.cshtml");
    }

    [ApiController]
    [Authorize]
    [Route("api/dashboard")]
    public class DashboardApiController : ControllerBase
    {
        private readonly IDashboardService _dashboard;
        private readonly UserManager<ApplicationUser> _userManager;
        public DashboardApiController(IDashboardService dashboard, UserManager<ApplicationUser> userManager) 
        {
            _dashboard = dashboard;
            _userManager = userManager;
        }
        [HttpGet]
        [ResponseCache(NoStore = true, Location = ResponseCacheLocation.None)]
        public async Task<ActionResult<DashboardViewModel>> Get()
        {
            var user = await _userManager.GetUserAsync(User);

            if (user is null) return Unauthorized();

            var firstName = user.FullName?.Split(' ', StringSplitOptions.RemoveEmptyEntries).First();
            return await _dashboard.BuildAsync(user.Id, firstName?? "there");
        }
    }
}
