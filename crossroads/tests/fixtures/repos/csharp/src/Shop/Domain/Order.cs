using Microsoft.AspNetCore.Mvc;
using Shop.Billing;

namespace Shop.Domain;

public class Order : ControllerBase { }
public interface IRepo { }
public abstract class Entity { }
public record Money(decimal Amount);
public record struct Point(int X, int Y);
public class Box<T> where T : class { }
