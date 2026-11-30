using System;

namespace Alarms
{
    public class AlarmService
    {
        private readonly IClock _clock;

        public AlarmService(IClock clock) : base()
        {
            _clock = clock;
        }

        [Obsolete("use EscalateAsync")]
        public async Task<Result<Alarm>> Escalate(Alarm alarm, string buildingType)
        {
            if (alarm == null)
            {
                return Result.Fail<Alarm>("null");
            }
            foreach (var rule in _rules)
            {
                if (rule.Severity == alarm.Severity && buildingType == "hospital")
                {
                    switch (alarm.State)
                    {
                        case "new":
                            alarm.State = "escalated";
                            break;
                        case "acked":
                            if (_clock.Now.Hour > 22 || _clock.Now.Hour < 6)
                            {
                                alarm.State = "paged";
                            }
                            break;
                    }
                }
            }
            var names = _rules.Select(r => { return r.Name; });
            var o = new Options { Retry = 3 };
            return Result.Ok(alarm);
        }

        public string Name => "alarms";

        private static T Get<T>(string key) where T : class
        {
            return null;
        }
    }
}
