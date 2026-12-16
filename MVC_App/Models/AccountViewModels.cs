using System.ComponentModel.DataAnnotations;
using System.Reflection.Metadata;

namespace MVC_App.Models
{
    public class LoginViewModel
    {
        [Required, EmailAddress]
        public string Email { get; set; } = "";
        [Required, MinLength(8),DataType(DataType.Password)]
        public string Password { get; set; } = "";
        public bool RememberMe { get; set; }
    }

    public class RegisterViewModel
    {
        [Required]
        public string FullName { get; set; } = "";
        [Required, EmailAddress]
        public string Email { get; set; } = "";
        [Required, DataType(DataType.Password)]
        public string Password { get; set; } = "";
        [Compare(nameof(Password)), DataType(DataType.Password)]
        public string ConfirmPassword { get; set; } = "";
    }

    public class DashboardViewModel
    {
        public string Name { get; set; } = "";
        public string Period { get; set; } = "";
        public double NetWorth { get; set; }
        public double PreviousNetWorth  { get; set; }
        public double Income {  get; set; }
        public double Expenses { get; set; }
        public double MonthlySurplus { get; set; }
        public List<BudgetLine> Budget { get; set; } = new();
        public List<EconomicFactor> Factors { get; set; } = new();
        public List<Scenario> Scenarios { get; set; } = new();
    }

    public class BudgetLine
    {
        public string Category { get; set; } = "";
        public double Limit { get; set; }
        public double Spent { get; set; }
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
        public double Ret {  get; set; }
        public double Inf { get; set; }
        public double Income { get; set; }
    }
}
