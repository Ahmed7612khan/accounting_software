


  

$(`#product_name_id_1`).select2();
$('#party_select').select2()
$('#purchase_select').select2()
$('#sale_select').select2()


$("#destination_id").select2()
$("#delivery_courier").select2()
$("#service_type_id").select2()




function deleteForm(length) {
    // console.log(myLen);
    var formToDelete = document.querySelector(`.order_tr_row[data-formindex="${length}"]`);
    var last_len = parseInt(length)
    if (formToDelete && last_len > 1) {
      formToDelete.remove();
    }
    total_calu()

  }


  $(document).ready(function () {
    $('#customer_select_vendor').select2();
  });

  $(document).ready(function () {
    $('.product_code_select_change').select2();
  });



  $('#apend_container').on('change' , '.product_code_select_change' , function(){
    var row_id = $(this).data('rowid')
    GetData(row_id)

  })


  
  $('#apend_container').on('keyup' , '.common_inp_change' , function(){
    total_calu()
  })

  $('.common_select_change').change(function(){
    total_calu()
  })




  $("#party_select").change(function(){

    var tax_val =  $("#party_select > option:selected").data('taxperc')
    var credits_day =  $("#party_select > option:selected").data('creditdata')
    var payment_trm =  $("#party_select > option:selected").data('trem')
    var tax_236H =  $("#party_select > option:selected").data('advtaxh')
    var tax_236H_per =  $("#party_select > option:selected").data('advtaxhper')
    var tax_236G =  $("#party_select > option:selected").data('advtaxg')
    var tax_236G_per =  $("#party_select > option:selected").data('advtaxgper')

    if (tax_236H == "True"){
      $("#adv_tax_row").css({"display" : "table-row"})
      $("#sub_total_row").css({"display" : "table-row"})
      $("#adv_tax_span").text(tax_236H_per)
      $("#236_tax_per_inp").val(tax_236H_per)
      $("#adv_tax_type").text("(236H)")
    }
    else if (tax_236G == "True"){
        $("#adv_tax_row").css({"display" : "table-row"})
        $("#sub_total_row").css({"display" : "table-row"})
        $("#adv_tax_span").text(tax_236G_per)
        $("#236_tax_per_inp").val(tax_236G_per)
        $("#adv_tax_type").text("(236G)")
    }
    else{
      $("#adv_tax_row").css({"display" : "none"})
      $("#sub_total_row").css({"display" : "none"})
      $("#adv_tax_span").text(0)
      $("#236_tax_per_inp").val(0)
      $("#adv_tax_type").text("")
    }

    
    $("#party_tax").val(tax_val)
    $("#party_credits_day").val(parseInt(credits_day))
    $("#party_payment_trem").val(parseInt(payment_trm))


    total_calu()

  })



  





  function total_calu() {

    var gross_total = 0
    var dis_total = 0
    var sales_tax_total = 0
    var further_tax_total = 0
    var net_total = 0

    $("#apend_container .product_code_select_change").each(function (index) {
      var row_id = $(this).data('rowid')

      var row_qty = $('#apend_container #qty_pri_id_' + row_id + '').val()
      var rate_val = getNumericValue($('#apend_container #rate_id_'+row_id+'').val())

      var gross_amo_num = Number(parseFloat(parseFloat(row_qty) * Number(parseFloat(rate_val))).toFixed(2))
    
      var gross_amo = $('#apend_container #gross_amount_id_' + row_id + '').val(formatNumberValue(`${gross_amo_num}`))
      var dis_per = $('#apend_container #discount_percentage_id_' + row_id + '').val()

      if (dis_per == undefined || dis_per == '' || dis_per == null || dis_per == 0){
        var dis_amo = Number(parseFloat($('#apend_container #disc_amount_id_' + row_id + '').val() || 0))
        
      }else{
        var dis_amo_num =  Number((gross_amo_num * parseFloat(dis_per)) / 100)
        var set_dis_amo  = $('#apend_container #disc_amount_id_' + row_id + '').val(dis_amo_num.toFixed(2))
        var dis_amo = Number(parseFloat($('#apend_container #disc_amount_id_' + row_id + '').val() || 0))
     
      }

      var excl_amo_num = gross_amo_num - dis_amo
      var excl_sale_tax = $('#apend_container #excl_sale_tax_id_' + row_id + '').val(formatNumberValue(`${excl_amo_num.toFixed(2)}`))

      // check_tax_type 

      var tax_wise = $("#sale_tax_type").val()
      var Gst  =  $("#gst").val()
      if (Gst == "Yes"){
        if (tax_wise == "Item Wise Tax"){
            var sale_tax_per = $('#apend_container #sale_tax_per_val_id_' + row_id + '').val()
            $('#apend_container #sale_tax_per_id_' + row_id + '').val(sale_tax_per)
          }

        else if (tax_wise == "Party Wise Tax"){
          var sale_tax_per = $('#party_tax').val()
          $('#apend_container #sale_tax_per_id_' + row_id + '').val(sale_tax_per)
        }
        else{
          var sale_tax_per = $('#apend_container #sale_tax_per_id_' + row_id + '').val()
        }

      }else{
        var sale_tax_per = 0
        $('#apend_container #sale_tax_per_id_' + row_id + '').val(0)
      }

      // var sale_tax_amo_num =  Number((excl_amo_num * parseFloat(sale_tax_per)) / 100)
      var sale_tax_amo_num = ((excl_amo_num * parseFloat(sale_tax_per)) / 100);
      sale_tax_amo_num = parseFloat(sale_tax_amo_num.toFixed(2));

      var sale_tax_amo = $('#apend_container #sale_tax_amo_id_' + row_id + '').val(formatNumberValue(`${sale_tax_amo_num.toFixed(2)}`))


      var further_tax_per = $('#apend_container #further_tax_per_id_' + row_id + '').val()

      var further_tax_amo_num = ((excl_amo_num * parseFloat(further_tax_per)) / 100);
      further_tax_amo_num = parseFloat(further_tax_amo_num.toFixed(2));

      var further_tax_amo = $('#apend_container #further_tax_amount_id_' + row_id + '').val(formatNumberValue(`${further_tax_amo_num.toFixed(2)}`))


      var row_net_total_amo = excl_amo_num + sale_tax_amo_num + further_tax_amo_num
      var row_net_total = $('#apend_container #net_total_id_' + row_id + '').val(formatNumberValue(`${row_net_total_amo.toFixed(2)}`))
      

      if ($('#del_check_box_'+row_id+'').is(":checked")){

      }else{

        net_total+=row_net_total_amo
        dis_total+=dis_amo 
        gross_total+=gross_amo_num
        sales_tax_total+=sale_tax_amo_num
        further_tax_total+=further_tax_amo_num
      }


    });


    var advance_tax_per = $("#236_tax_per_inp").val()

    var advance_tax_amo_num = ((net_total * parseFloat(advance_tax_per)) / 100);
    advance_tax_amo_num = parseFloat(advance_tax_amo_num.toFixed(2));
    $("#advance_tax_amount_total").val(formatNumberValue(`${advance_tax_amo_num.toFixed(2)}`))

    $("#gross_amount_total").val(gross_total.toFixed(2).toString().replace(/\B(?<!\.\d*)(?=(\d{3})+(?!\d))/g, ","))
    $("#disc_amount_total").val(dis_total.toFixed(2).toString().replace(/\B(?<!\.\d*)(?=(\d{3})+(?!\d))/g, ","))
    $("#sale_tax_amount_total").val(sales_tax_total.toFixed(2).toString().replace(/\B(?<!\.\d*)(?=(\d{3})+(?!\d))/g, ","))
    $("#further_tax_amount_total").val(further_tax_total.toFixed(2).toString().replace(/\B(?<!\.\d*)(?=(\d{3})+(?!\d))/g, ","))
    $("#sub_amount_total").val(net_total.toFixed(2).toString().replace(/\B(?<!\.\d*)(?=(\d{3})+(?!\d))/g, ","))
    net_with_advance_tax = net_total + advance_tax_amo_num
    $("#overall_net_total").text(net_with_advance_tax.toFixed(2).toString().replace(/\B(?<!\.\d*)(?=(\d{3})+(?!\d))/g, ","))


 
    // var amount_comma = create_net_total.toFixed(2).toString().replace(/\B(?<!\.\d*)(?=(\d{3})+(?!\d))/g, ",");
    // $("#net_total").text(amount_comma)
    // $("#net_total_inp").val(create_net_total.toFixed(1))





  }



  function GetData(index) {
  
      
      var prod_id = $("#product_name_id_"+index+"").val();

      $.ajax({
        url: "/api/get_product_detail/",
        data: {
          "prod_id": prod_id, // Send the prod_id as a key-value pair
        },
        success: function (res) {


        
          var uom_sec = res.data.sec_uom
          var rate = res.data.Purchase_Price
          var pri_uom = res.data.pri_uom
          var discount = res.data.discount
          var sales_tax = res.data.sales_tax
          // var Closing_Balance = res.data.Closing_Balance
          // var Code = res.data.Code
          // var Opening_Balance = res.data.Opening_Balance
          // var category = res.data.category
          // var company = res.data.company
          // var currency = res.data.currency
          // var dead = res.data.dead
          // var price_list = res.data.price_list
          // var territory_uom = res.data.territory_uom

          
          $(`#apend_container #uom_pri_id_${index}`).val(pri_uom)
          $(`#apend_container #uom_sec_id_${index}`).val(uom_sec)
          $(`#apend_container #rate_id_${index}`).val(formatNumberValue(""+rate+""))
          $(`#apend_container #discount_percentage_id_${index}`).val(discount)
          $(`#apend_container #sale_tax_per_val_id_${index}`).val(sales_tax)
          
          
          var tax_wise = $("#sale_tax_type").val()
          var Gst  =  $("#gst").val()
          if (Gst == "Yes"){
            if (tax_wise == "Item Wise Tax"){
              $(`#apend_container #sale_tax_per_id_${index}`).val(sales_tax)
              }
            else if (tax_wise == "Party Wise Tax"){
              var sale_tax_per = $('#party_tax').val()
              $(`#apend_container #sale_tax_per_id_${index}`).val(sale_tax_per)
            }
            else{
              var sale_tax_per = $(`#apend_container #sale_tax_per_id_${index}`).val()
              
            }

          }else{
            $(`#apend_container #sale_tax_per_id_${index}`).val(0)
          }
          

          total_calu()

        



        },
      });
    

  }


  // function calculateAmountsDynamic(percentage, updated_amount, index) {
  //   var qty = $(`#qty_pri_${index}`).val();
  //   var rate = $(`#rate_${index}`).val();
  //   var result = qty * rate;

  //   // Update the gross amount
  //   $(`#gross_amount_${index}`).val(result);

  //   var gross_amount = $(`#gross_amount_${index}`).val();
  //   var sale_tax_per = $(`#sale_tax_per_${index}`).val();

  //   var discount_amo = (gross_amount * percentage) / 100;

  //   var excl_sale_tax = gross_amount - discount_amo

  //   var sales_tax_amount = (excl_sale_tax * sale_tax_per) / 100
  //   $(`#sale_tax_amo_${index}`).val(sales_tax_amount)
  //   var net_total = excl_sale_tax + sales_tax_amount
  //   $(`#net_total_${index}`).val(net_total)



  //   $(`#excl_sale_tax_${index}`).val(excl_sale_tax);
  //   $(updated_amount).val(discount_amo);

  // }


  // function calculateAmounts(percentage, updated_amount) {
  //   var qty = $("#qty_pri").val();
  //   var rate = $("#rate").val();
  //   var result = qty * rate;

  //   // Update the gross amount
  //   $("#gross_amount").val(result);

  //   var gross_amount = $("#gross_amount").val();
  //   var sale_tax_per = $("#sale_tax_per").val();

  //   var discount_amo = (gross_amount * percentage) / 100;

  //   var excl_sale_tax = gross_amount - discount_amo

  //   var sales_tax_amount = (excl_sale_tax * sale_tax_per) / 100
  //   $("#sale_tax_amo").val(sales_tax_amount)
  //   var net_total = excl_sale_tax + sales_tax_amount
  //   $("#net_total").val(net_total)



  //   $("#excl_sale_tax").val(excl_sale_tax);
  //   $(updated_amount).val(discount_amo);
  // }
  // function calculateTotalForClass(className, targetElement) {
  //   var totalValue = 0;
  //   $(className).each(function () {
  //     totalValue += parseFloat($(this).val()) || 0;
  //   });

  //   $(targetElement).attr("value", totalValue.toFixed(2));
  // }

  // // Call the function on keyup event
  // $("#qty_pri").keyup(function () {
  //   var discount_percentage = $("#discount_percentage").val()
  //   var sale_tax_per = $("#sale_tax_per").val()
  //   var disc_amo = $("#disc_amo").val()




  //   calculateAmounts(discount_percentage, $("#disc_amo"));
  //   // calculateAmounts(sale_tax_per , $("#sale_tax_amo"));

  //   calculateTotalForClass(".gross_amount", "#gross_amount_total");
  //   calculateTotalForClass(".disc_amo", "#disc_amount_total");
  //   calculateTotalForClass(".sale_tax_amo", "#sale_tax_amount_total");

  //   var gross_amount_total = $("#gross_amount_total").val()
  //   var disc_amount_total = $("#disc_amount_total").val()
  //   var sale_tax_amount_total = $("#sale_tax_amount_total").val()

  //   var grand_total = parseFloat(gross_amount_total) + parseFloat(disc_amount_total) + parseFloat(sale_tax_amount_total)
  //   $("#grand_total").text(grand_total)


  // });



  // $("#gst").select2();
  // $("#invoice_type_select_id").select2();
  // $("#sale_tax_type").select2();
  // $("#uom_pri").select2();
  // $("#uom_sec").select2();



  function deletecheck(source) {

    if (source.checked){
        var selected_val  = source.dataset.delid
        source.value = selected_val
    }
    else{
        source.value = ''
    }

    total_calu()
}




  window.addEventListener('load', function () {
    document.getElementById('attachment_id').addEventListener('change', function () {
      if (this.files && this.files[0]) {
        var img = document.getElementById('attachment_preview_img');
        img.onload = () => {
          URL.revokeObjectURL(img.src);  // no longer needed, free memory
        }

        img.src = URL.createObjectURL(this.files[0]); // set src to blob url
        document.getElementById('attachment_preview_id').style.display = "block"


      }
      else {
        document.getElementById('attachment_preview_id').style.display = "none"
      }
    });
  });


  function goBack() {
    window.history.back();
  }



function formatNumberValue(value) {
    // Remove non-digit characters, except for the decimal point
    let val = value.replace(/,/g, '');
    
    // Format the number with commas
    var comma_val = Number(val).toLocaleString('en-US')
    if (comma_val != "NaN"){
      return comma_val

    }else{
      return 0
    }

    
}


function formatNumberInput(input) {
   
    const value = input.value;
    // Remove non-numeric characters except for decimal points
    const numericValue = value.replace(/[^0-9.]/g, '');
    // If it contains a decimal, split the value into two parts (integer and decimal)
    let parts = numericValue.split('.');
    parts[0] = parts[0].replace(/\B(?=(\d{3})+(?!\d))/g, ','); // Add commas to the integer part

    // Join the integer and decimal parts again
    input.value = parts.join('.');

}


function numberblur(input){
  input.value = parseFloat(input.value.replace(/,/g, '')).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}


function getNumericValue(value) {
    // Remove commas and parse as a number
    return parseFloat(value.replace(/,/g, ''));
}



$("#apend_container").on('keydown', 'input[pattern]', function(e){
  var input = $(this);
  var oldVal = input.val();
  var regex = new RegExp(input.attr('pattern'), 'g');

  setTimeout(function(){
    var newVal = input.val();
    if(!regex.test(newVal)){
      input.val(oldVal); 
    }
  }, 1);
});