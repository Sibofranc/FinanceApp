namespace MVC_App.Models
{
    public class Account
    {
        public int Id { get; set; }
        public string UserId { get; set; } = "";
        public string Name { get; set; } = "";
        public decimal Balance { get; set; }
        public decimal LastMonthBalance { get; set; }
    }
    public class BudgetCategory
    {
        public int Id { get; set; }
        public string UserId { get; set; } = "";
        public string Name { get; set; } = "";
        public decimal MonthlyLimit { get; set; }
    }
    public class Transaction
    {
        public int Id { get; set; }
        public string UserId { get; set; } = "";
        public int CategoryId { get; set; }
        public DateTime Date { get; set; }
        public decimal Amount { get; set; }
        public string? Description { get; set; }
    }
}
