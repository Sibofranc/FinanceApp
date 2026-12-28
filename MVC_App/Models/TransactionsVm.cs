using MVC_App.Data.Service;

namespace MVC_App.Models
{
    public class TransactionsVm
    {
        public bool Connected { get; set; }
        public List<Tx> Items { get; set; } = new();
        public string? DateFrom{ get; set; }
        public string? DateTo { get; set; }
        public string? Category { get; set; }
        public int Page { get; set; } = 1;
        public bool HasNext { get; set; }
        public string? Message { get; set; }
        public string? Error { get; set; }
    }
}
