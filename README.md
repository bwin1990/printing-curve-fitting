# 圆弧补偿轨迹计算工具

用于根据 5 个喷头打印区间的实测斜率，拟合一条严格经过指定点的统一圆弧，
并生成 TrioMotion `MOVECIRC` 参数。

## 运行

系统要求：Windows、Python 3.11 或更高版本。程序只使用 Python 标准库，
不需要安装 NumPy、SciPy 或其他依赖。

双击 `启动程序.bat`，或者在项目目录执行：

```powershell
python run_app.py
```

运行测试：

```powershell
python -m unittest discover -v
```

## 输入约定

- 5 个测量区间只需输入第一段的 X 起点；其余区间按现有数据的相对位置自动平移
  （相邻区间相差 38 mm，每段长度为 92.6 mm）。
- `measured`：输入未补偿时的打印斜率，程序自动取反并乘以补偿比例。
- `target`：输入值直接作为目标补偿斜率。
- 斜率必须使用带符号的 `ΔY/ΔX`，禁止把 `ΔX` 改成绝对值。
- `interval` 使用整个打印区间的割线斜率拟合，是默认和推荐方式。
- 首次设备验证建议使用 50% 补偿比例。

## MOVECIRC 限制

第一参数 `endX` 只允许：

- `-350 mm`
- `-300 mm`

界面通过只读下拉框保证该约束。程序同时给出 `direction=0` 和
`direction=1` 两条候选命令。0/1 与顺逆时针的实际映射必须按照控制器型号、
固件和 `BASE` 轴顺序确认，并先进行低速空跑验证。

## CSV 导入格式

CSV 必须有 5 行，列名如下：

```text
name,x_start,x_end,input_slope,weight
```

可直接参考 `example_input.csv`。

## 数学说明

内部采用圆弧有符号曲率参数：

```text
z(x) = k*x + b = slope / sqrt(1+slope^2)
R = 1/abs(k)
q = -sign(k)
xc = -b/k
```

区间斜率直接由区间两端计算。Y 坐标以固定通过点为基准计算，避免超大半径下
`yc + sqrt(...)` 产生浮点数消减。
