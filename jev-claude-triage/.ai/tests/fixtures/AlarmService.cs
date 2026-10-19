using System;
using System.Collections.Generic;
using System.Net.Http;
using System.Threading.Tasks;

namespace Building.Alarms;

public class AlarmService
{
    private readonly HttpClient _http = new();

    public string Escalate(Alarm alarm, string buildingType, bool acknowledged)
    {
        var hour = DateTime.Now.Hour;
        if (alarm.Severity == "critical" && buildingType == "hospital")
        {
            return "call-oncall-now";
        }
        else if (alarm.Severity == "critical" && hour < 7)
        {
            return acknowledged ? "wait" : "call-oncall";
        }
        else if (alarm.Severity == "major" && buildingType == "office" && !acknowledged)
        {
            return "email-team";
        }
        else if (alarm.Severity == "major" && hour > 18)
        {
            return "sms-team";
        }
        else if (alarm.Severity == "minor")
        {
            return "log";
        }
        return "ignore";
    }

    public void HandleAck(Alarm alarm, string user)
    {
        switch (alarm.Status)
        {
            case "open":
                alarm.Status = "acknowledged";
                alarm.AckedBy = user;
                break;
            case "acknowledged":
                throw new InvalidOperationException("already acknowledged");
            case "closed":
                throw new InvalidOperationException("alarm is closed");
            case "snoozed":
                alarm.Status = "acknowledged";
                break;
        }
    }

    public async void Notify(Alarm alarm)
    {
        Task.Run(() => _http.PostAsync("https://pager.example/api", null));
        await Task.Delay(10);
    }

    public List<string> CriticalIds(List<Alarm> alarms)
    {
        var result = new List<string>();
        foreach (var a in alarms)
        {
            if (a.Severity == "critical")
            {
                result.Add(a.Id);
            }
        }
        return result;
    }

    public int Add(int a, int b) => a + b;
}

public class Alarm
{
    public string Id { get; set; } = "";
    public string Severity { get; set; } = "";
    public string Status { get; set; } = "";
    public string? AckedBy { get; set; }
}
