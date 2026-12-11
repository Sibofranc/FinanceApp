using Microsoft.AspNetCore.Identity;

namespace MVC_App.Models
{
    public class ApplicationUser : IdentityUser
    {
        public string? FullName { get; set; }
    }
}
